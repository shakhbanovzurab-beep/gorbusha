"""Retrying a model round without losing the tool progress of the turn.

A provider can drop a stream, time out, or finish an empty answer — reasoning models can spend
the whole output limit on hidden reasoning before writing anything. Retrying is safe only when
the round produced no text yet: the request still carries every earlier tool result, and the
answer buffer has nothing to duplicate. A transient failure therefore gets one more attempt;
an empty answer is asked for again with reasoning disabled while keeping the round's tools, so
a task that still needs actions can continue, and then on the route's or the configured
standard fallback models. Progress before the failed call stays in the run.
"""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import replace
from typing import Final

import structlog

from gorbusha.core.ai.calls import CallContext, ModelRef, ModelRoute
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
# Служебная разметка вызова инструмента, которую рассуждающая модель иногда пишет в текст,
# когда инструментов нет: это не ответ человеку.
TOOL_MARKUP: Final = ("<｜DSML｜", "｜DSML｜", "<tool_call", "<function_call>")
log = structlog.stdlib.get_logger(__name__)


def _transient(error: AiCallError) -> bool:
    return error.retryable and error.failure in RETRY_FAILURES


def usable_text(text: str) -> bool:
    """Whether a model's text is an answer to the person, not leaked tool-call markup."""
    stripped = text.strip()
    return bool(stripped) and not any(marker in stripped for marker in TOOL_MARKUP)


def _candidates(route: ModelRoute) -> tuple[ModelRoute, ...]:
    """The round's route, then other models of the route (its fallbacks and standard)."""
    seen = {route.primary.model}
    found = [route]
    models: list[ModelRef] = [*route.fallbacks]
    if route.standard is not None:
        models.append(route.standard)
    for model in models:
        if model.model in seen:
            continue
        seen.add(model.model)
        found.append(ModelRoute(model))
    return tuple(found)


def with_backup(route: ModelRoute, backup: ModelRoute | None) -> ModelRoute:
    """The route with the configured standard route's models as extra fallbacks."""
    if backup is None:
        return route
    models = list(route.fallbacks)
    seen = {route.primary.model, *(model.model for model in models)}
    for model in (*backup.models, *((backup.standard,) if backup.standard else ())):
        if model.model not in seen:
            seen.add(model.model)
            models.append(model)
    return replace(route, fallbacks=tuple(models))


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
    """Retry an empty round with reasoning off, keeping its tools, then on fallback models."""
    log.warning("Leo: модель закончила раунд без текста — повторяю без рассуждения")
    note = text_message(Role.USER, EMPTY_ANSWER)
    again = replace(
        request,
        messages=(*request.messages, note),
        reasoning=ReasoningEffort.NONE,
    )
    allow_calls = bool(request.tools)
    candidates = _candidates(route)
    last_error: AiCallError | None = None
    for index, candidate in enumerate(candidates):
        if index > 0:
            log.warning(
                "Leo: пробую другую модель для пустого ответа",
                model=candidate.primary.model,
            )
        suffix = ":empty" if index == 0 else f":empty:{index}"
        worded = replace(context, effect_key=f"{context.effect_key}{suffix}")
        try:
            answer = await stream_round(buffer, stream_once, worded, candidate, again)
        except AiCallError as error:
            last_error = error
            continue
        if not allow_calls and answer.tool_calls:
            answer = replace(answer, tool_calls=())
        if answer.tool_calls or usable_text(answer.text):
            return answer
        last_error = None
    if last_error is not None:
        raise last_error
    raise EmptyAnswerError
