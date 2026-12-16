"""Retrying a model round without losing the tool progress of the turn.

A provider can drop a stream, time out, or finish an empty answer. Retrying is safe only
when the round produced no text yet: the request still carries every earlier tool result,
and the answer buffer has nothing to duplicate. A transient failure therefore gets one
more attempt; an empty answer is asked for again in words with minimal reasoning and then
on a fallback model when the route names one. Progress before the failed call stays in the run.
"""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import replace
from typing import Final

import structlog

from gorbusha.core.ai.calls import CallContext, ModelRoute
from gorbusha.core.ai.errors import AiCallError, AiFailure
from gorbusha.core.ai.requests import ChatRequest, ReasoningEffort, Role
from gorbusha.features.agent.application.model_stream import AnswerBuffer, EmptyAnswerError
from gorbusha.features.agent.application.run_context import text_message
from gorbusha.features.agent.infrastructure.prompts import EMPTY_ANSWER
from gorbusha.features.agent.infrastructure.turn_graph import ModelAnswer

type StreamOnce = Callable[[CallContext, ModelRoute, ChatRequest], Awaitable[ModelAnswer]]

RETRY_FAILURES: Final = frozenset(
    {
        AiFailure.PROVIDER_ERROR,
        AiFailure.DEADLINE_EXCEEDED,
        AiFailure.RATE_LIMITED,
        AiFailure.RETRY_LATER,
        AiFailure.MODEL_UNAVAILABLE,
    }
)
ROUND_ATTEMPTS: Final = 2
RETRY_PAUSE: Final = 0.25
log = structlog.stdlib.get_logger(__name__)


def _transient(error: AiCallError) -> bool:
    return error.retryable and error.failure in RETRY_FAILURES


def _fallbacks(route: ModelRoute) -> tuple[ModelRoute, ...]:
    """Other models of the route, each as its own route, in the order they are tried."""
    seen = {route.primary.model}
    found: list[ModelRoute] = []
    for model in (*route.fallbacks, *((route.standard,) if route.standard else ())):
        if model.model not in seen:
            seen.add(model.model)
            found.append(ModelRoute(model))
    return tuple(found)


async def stream_round(
    buffer: AnswerBuffer,
    stream_once: StreamOnce,
    context: CallContext,
    route: ModelRoute,
    request: ChatRequest,
) -> ModelAnswer:
    """The round's answer, retrying a transient failure only before any text arrived."""
    for attempt in range(1, ROUND_ATTEMPTS + 1):
        attempt_context = (
            context
            if attempt == 1
            else replace(context, effect_key=f"{context.effect_key}:retry{attempt}")
        )
        try:
            return await stream_once(attempt_context, route, request)
        except AiCallError as error:
            empty_round = not buffer.round_text.strip()
            if attempt == ROUND_ATTEMPTS or not empty_round or not _transient(error):
                raise
            log.warning(
                "Leo: поток модели прервался, повторяю раунд",
                failure=error.failure.value,
                attempt=attempt,
            )
            await asyncio.sleep(RETRY_PAUSE * attempt)
    raise EmptyAnswerError


async def worded_answer(
    buffer: AnswerBuffer,
    stream_once: StreamOnce,
    context: CallContext,
    route: ModelRoute,
    request: ChatRequest,
) -> ModelAnswer:
    """Ask once more in words with minimal reasoning, then try the route's fallback models."""
    log.warning("Leo: модель закончила ход без слов — прошу ответ ещё раз")
    note = text_message(Role.USER, EMPTY_ANSWER)
    again = replace(
        request,
        messages=(*request.messages, note),
        tools=(),
        reasoning=ReasoningEffort.MINIMAL,
    )
    candidates = (route, *_fallbacks(route))
    last_error: AiCallError | None = None
    for index, candidate in enumerate(candidates):
        if index > 0:
            log.warning("Leo: пробую запасную модель для ответа", model=candidate.primary.model)
        suffix = ":worded" if index == 0 else f":worded:{index}"
        worded = replace(context, effect_key=f"{context.effect_key}{suffix}")
        try:
            answer = await stream_round(buffer, stream_once, worded, candidate, again)
        except AiCallError as error:
            last_error = error
            continue
        last_error = None
        if answer.text.strip():
            return replace(answer, tool_calls=())
    if last_error is not None:
        raise last_error
    raise EmptyAnswerError
