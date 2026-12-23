"""Calling the model for one round of a segment: streaming, retry and fallback (Leo §8.3).

What the person sees is always the round's one answer: the words of an attempt that broke, was
refused or wrote its tool call as text are withdrawn from the stream before the next attempt or
the failure. An answer the token limit cut is carried on in the same reply, so nobody has to ask
Leo to continue; it stops when the model adds nothing new or the segment's time is over.
"""

from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from typing import Final

import structlog

from gorbusha.core.ai.calls import CallContext, ModelRoute
from gorbusha.core.ai.errors import AiCallError, AiFailure
from gorbusha.core.ai.requests import (
    ChatMessage,
    ChatRequest,
    ImagePart,
    ReasoningEffort,
    Role,
    TextPart,
)
from gorbusha.features.agent.application.model_round import (
    stream_round,
    usable_text,
    with_backup,
    worded_answer,
)
from gorbusha.features.agent.application.model_stream import (
    ROUND_BREAK,
    EmptyAnswerError,
    ModelStalledError,
    stream_answer,
)
from gorbusha.features.agent.application.run_engine_parts import EngineParts
from gorbusha.features.agent.application.run_steps_types import RunState
from gorbusha.features.agent.application.run_work import summed
from gorbusha.features.agent.application.steps_checkpoint import segment_expired
from gorbusha.features.agent.domain.stream import EventKind
from gorbusha.features.agent.infrastructure.prompts import CARRY_ON
from gorbusha.features.agent.infrastructure.turn_graph import (
    LENGTH_FINISH,
    REFUSED_FINISH,
    ModelAnswer,
)

# По такому хвосту видно, что обрезанное продолжение повторяет уже сказанное.
LOOP_TAIL: Final = 400
log = structlog.stdlib.get_logger(__name__)


def with_images(request: ChatRequest, images: tuple[ImagePart, ...]) -> ChatRequest:
    """The request with the question's images beside its text, in its last message."""
    if not images:
        return request
    *before, question = request.messages
    asked = replace(question, parts=(*question.parts, *images))
    return replace(request, messages=(*before, asked))


def carrying_on(request: ChatRequest, said: str) -> ChatRequest:
    """The same request with the reply so far and the word to go on from where it stopped."""
    messages = (
        *request.messages,
        ChatMessage(Role.ASSISTANT, (TextPart(said),)),
        ChatMessage(Role.USER, (TextPart(CARRY_ON),)),
    )
    return replace(request, messages=messages, reasoning=ReasoningEffort.NONE)


def goes_on(said: str, more: ModelAnswer) -> bool:
    """Whether a continuation adds to the reply: words, and not the same ones again."""
    if more.tool_calls or not usable_text(more.text):
        return False
    return more.finish_reason != LENGTH_FINISH or more.text.strip()[-LOOP_TAIL:] not in said


class ModelCaller:
    """Calls the model for one round: streaming, retries and fallback, as the run sees it."""

    def __init__(
        self,
        parts: EngineParts,
        run: RunState,
        monotonic: Callable[[], float],
    ) -> None:
        self._parts = parts
        self._run = run
        self._monotonic = monotonic
        self._opened = monotonic()

    async def stream_once(
        self,
        context: CallContext,
        route: ModelRoute,
        request: ChatRequest,
        *,
        seam: str = ROUND_BREAK,
    ) -> ModelAnswer:
        """One model call, its text streamed; a tool round's preamble is dropped, a call no tool
        was offered for is ignored, and a reply the provider's filter cut is its refusal."""
        self._run.buffer.begin_round(seam)
        began = self._monotonic()
        deltas = self._parts.ai.stream_chat(context, route, request)
        try:
            answer = await stream_answer(deltas, self._run.buffer, self._parts.pace)
        finally:
            self._run.times.model += timedelta(seconds=self._monotonic() - began)
        if answer.finish_reason == REFUSED_FINISH:
            await self._withdraw()
            raise AiCallError(AiFailure.CONTENT_REFUSED)
        if not answer.tool_calls:
            return answer
        if not request.tools:
            return replace(answer, tool_calls=())
        await self._withdraw()
        return answer

    async def answer_round(
        self,
        context: CallContext,
        route: ModelRoute,
        asked: ChatRequest,
        *,
        reasoning_off: bool,
    ) -> tuple[ModelAnswer, bool]:
        """The round's answer; on an empty one retry without reasoning and on backup models."""
        self._run.buffer.begin_round()

        async def streamed(
            call: CallContext, chosen: ModelRoute, request: ChatRequest
        ) -> ModelAnswer:
            await self._withdraw()
            return await self.stream_once(call, chosen, request)

        answer = await stream_round(self._run.buffer, streamed, context, route, asked)
        if not answer.tool_calls and not usable_text(answer.text):
            reasoning_off = True
            self._parts.telemetry.metrics.work.mended("empty")
            backed = with_backup(route, self._parts.route)
            try:
                answer = await worded_answer(self._run.buffer, streamed, context, backed, asked)
            except EmptyAnswerError:
                await self._withdraw()
                raise
        return await self._whole(context, route, asked, answer), reasoning_off

    async def _whole(
        self, context: CallContext, route: ModelRoute, asked: ChatRequest, answer: ModelAnswer
    ) -> ModelAnswer:
        """The answer, carried on for as long as the token limit cuts it and it moves on."""
        part = 0
        while (
            answer.finish_reason == LENGTH_FINISH
            and not answer.tool_calls
            and not segment_expired(self._opened, self._monotonic())
        ):
            part += 1
            call = replace(context, effect_key=f"{context.effect_key}:more{part}")
            log.info("Leo: ответ упёрся в предел длины, продолжаю его", part=part)
            self._parts.telemetry.metrics.work.mended("length")
            try:
                more = await self.stream_once(call, route, carrying_on(asked, answer.text), seam="")
            except (AiCallError, ModelStalledError) as error:
                log.warning("Leo: ответ не продолжен", error_type=type(error).__name__)
                return answer
            if not goes_on(answer.text, more):
                await self._withdraw()
                return answer
            answer = replace(
                more,
                text=answer.text + more.text,
                usage=summed([answer.usage, more.usage]),
                first_token_ms=answer.first_token_ms,
            )
        return answer

    async def _withdraw(self) -> None:
        """Take the current attempt's words back from the reply and from the stream."""
        if self._run.buffer.discard_round():
            await self._run.emitter.emit(EventKind.TEXT_REPLACE, {"text": self._run.buffer.text})
