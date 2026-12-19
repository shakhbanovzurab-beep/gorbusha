"""Calling one model round with a context fitted to the model and recovering from overflow.

The proactive fit runs before every call. When the provider still refuses a request as longer
than it accepts (`CONTEXT_LENGTH_EXCEEDED` or the local cap's `INPUT_TOO_LARGE`), the same
round is asked again from the canonical history under a progressively smaller context target
and a fresh effect key, instead of ending the run with `model_context_exceeded`. A context
failure after answer text has begun is not retried: that answer is already streamed.
"""

from dataclasses import replace
from typing import Final

import structlog

from gorbusha.core.ai.calls import CallContext, ModelRoute
from gorbusha.core.ai.errors import AiCallError, AiFailure
from gorbusha.core.ai.requests import ChatRequest, ReasoningEffort, Role, ToolSchema
from gorbusha.features.agent.application.run_context import text_message
from gorbusha.features.agent.application.run_context_window import FitStage, fit_context
from gorbusha.features.agent.application.run_engine_parts import EngineParts
from gorbusha.features.agent.application.run_steps_types import RunState
from gorbusha.features.agent.application.steps_model import ModelCaller
from gorbusha.features.agent.domain.run_compaction import FORCED_SHARES, request_tokens
from gorbusha.features.agent.infrastructure.turn_graph import ModelAnswer

CONTEXT_FAILURES: Final = frozenset({AiFailure.CONTEXT_LENGTH_EXCEEDED, AiFailure.INPUT_TOO_LARGE})
MAX_CONTEXT_RECOVERIES: Final = len(FORCED_SHARES)
log = structlog.stdlib.get_logger(__name__)


async def answer_with_context(  # noqa: PLR0913, PLR0917 — один аргумент на поле раунда
    parts: EngineParts,
    run: RunState,
    model: ModelCaller,
    request: ChatRequest,
    base_count: int,
    context: CallContext,
    route: ModelRoute,
    *,
    tools: tuple[ToolSchema, ...],
    note: str | None,
    reasoning_off: bool,
) -> tuple[ModelAnswer, bool]:
    """The round's answer through a fitted request, retrying overflow after compaction."""
    raw = replace(request, tools=tools)
    if note is not None:
        raw = replace(raw, messages=(*raw.messages, text_message(Role.USER, note)))
    if reasoning_off:
        raw = replace(raw, reasoning=ReasoningEffort.NONE)
    fitted = await fit_context(parts, run, raw, base_count, limit=context_limit(parts, route))
    asked = fitted.request
    attempt = 0
    while True:
        try:
            return await model.answer_round(
                context, route, asked, tools=bool(tools), reasoning_off=reasoning_off
            )
        except AiCallError as error:
            if (
                error.failure not in CONTEXT_FAILURES
                or attempt >= MAX_CONTEXT_RECOVERIES
                or run.buffer.round_text.strip()
            ):
                raise
            level = attempt
            attempt += 1
            log.warning(
                "Leo: контекст раунда не поместился — сжимаю и повторяю",
                failure=error.failure.value,
                level=level,
                round=run.work.round_number + 1,
            )
            stage = FitStage(level=level, previous_tokens=request_tokens(asked))
            fitted = await fit_context(
                parts, run, raw, base_count, stage, limit=context_limit(parts, route)
            )
            asked = fitted.request
            context = replace(context, effect_key=f"{context.effect_key}:compact{attempt}")


def context_limit(parts: EngineParts, route: ModelRoute) -> int:
    """The input window for this route: the primary model's configured window, else the cap."""
    primary = parts.model_context_tokens.get(route.primary.model)
    if primary is not None:
        return primary
    known = [
        parts.model_context_tokens[model.model]
        for model in route.models
        if model.model in parts.model_context_tokens
    ]
    return min(known) if known else parts.context_tokens
