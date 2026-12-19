"""Calling the model for one round of a segment: streaming, retry and fallback (Leo §8.3)."""

from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta

from gorbusha.core.ai.calls import CallContext, ModelRoute
from gorbusha.core.ai.requests import ChatRequest, ImagePart
from gorbusha.features.agent.application.model_round import stream_round, with_backup, worded_answer
from gorbusha.features.agent.application.model_stream import EmptyAnswerError, stream_answer
from gorbusha.features.agent.application.run_engine_parts import EngineParts
from gorbusha.features.agent.application.run_steps_types import RunState
from gorbusha.features.agent.domain.stream import EventKind
from gorbusha.features.agent.infrastructure.turn_graph import ModelAnswer


def with_images(request: ChatRequest, images: tuple[ImagePart, ...]) -> ChatRequest:
    """The request with the question's images beside its text, in its last message."""
    if not images:
        return request
    *before, question = request.messages
    asked = replace(question, parts=(*question.parts, *images))
    return replace(request, messages=(*before, asked))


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

    async def stream_once(
        self,
        context: CallContext,
        route: ModelRoute,
        request: ChatRequest,
    ) -> ModelAnswer:
        """One model call, its text streamed; a tool round's preamble is dropped."""
        self._run.buffer.begin_round()
        began = self._monotonic()
        deltas = self._parts.ai.stream_chat(context, route, request)
        try:
            answer = await stream_answer(deltas, self._run.buffer, self._parts.pace)
        finally:
            self._run.times.model += timedelta(seconds=self._monotonic() - began)
        if answer.tool_calls and self._run.buffer.discard_round():
            await self._run.emitter.emit(EventKind.TEXT_REPLACE, {"text": self._run.buffer.text})
        return answer

    async def answer_round(
        self,
        context: CallContext,
        route: ModelRoute,
        asked: ChatRequest,
        *,
        tools: bool,
        reasoning_off: bool,
    ) -> tuple[ModelAnswer, bool]:
        """The round's answer; on an empty one retry without reasoning and on backup models."""

        async def streamed(
            call: CallContext, chosen: ModelRoute, request: ChatRequest
        ) -> ModelAnswer:
            return await self.stream_once(call, chosen, request)

        answer = await stream_round(self._run.buffer, streamed, context, route, asked)
        if not tools and answer.tool_calls:
            answer = replace(answer, tool_calls=())
        if answer.tool_calls or answer.text.strip():
            return answer, reasoning_off
        answer = await worded_answer(
            self._run.buffer, streamed, context, with_backup(route, self._parts.route), asked
        )
        if not tools and answer.tool_calls:
            answer = replace(answer, tool_calls=())
        if not answer.tool_calls and not answer.text.strip():
            raise EmptyAnswerError
        return answer, True
