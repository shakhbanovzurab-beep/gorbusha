"""Failures put into a turn on purpose: what the model stream, or a tool, does wrong."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import Any

import pytest
from pydantic import BaseModel
from redis.asyncio.connection import AbstractConnection
from redis.exceptions import ConnectionError as ValkeyGoneError

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.ai.calls import CallContext, ModelRoute
from gorbusha.core.ai.errors import AiCallError, AiFailure
from gorbusha.core.ai.requests import ChatRequest
from gorbusha.core.ai.results import ChatDelta
from gorbusha.features.agent.application.eval_model import ScriptedRounds
from gorbusha.features.agent.application.run_engine_parts import ModelStreams
from gorbusha.features.agent.application.tool_registry import OfferedTool
from gorbusha.features.agent.application.tool_round import ToolRound
from gorbusha.features.agent.domain.eval_cases import EvalRound


@dataclass(frozen=True, slots=True)
class Break:
    """The provider fails: at once, or after it already wrote some words."""

    after: str = ""
    failure: AiFailure = AiFailure.PROVIDER_ERROR


class FaultyModel:
    """Plays rounds and breaks in order; the last step repeats for any later call."""

    def __init__(self, steps: Sequence[EvalRound | Break]) -> None:
        self._steps = tuple(steps)
        self.asked: list[ChatRequest] = []

    async def stream_chat(
        self, context: CallContext, route: ModelRoute, request: ChatRequest
    ) -> AsyncIterator[ChatDelta]:
        step = self._steps[min(len(self.asked), len(self._steps) - 1)]
        self.asked.append(request)
        if isinstance(step, Break):
            if step.after:
                yield ChatDelta(text=step.after)
                # Слова должны уйти человеку до обрыва, иначе это обрыв до текста.
                await asyncio.sleep(0.3)
            raise AiCallError(step.failure, retryable=True)
        async for delta in ScriptedRounds([step]).stream_chat(context, route, request):
            yield delta


class Outage:
    """Valkey as every client of the process sees it when its server goes away."""

    def __init__(self, patch: pytest.MonkeyPatch) -> None:
        self.gone = asyncio.Event()
        self.refused = 0
        for name in ("connect", "send_packed_command", "read_response"):
            patch.setattr(AbstractConnection, name, self._guarded(name))

    def _guarded(self, name: str) -> Callable[..., Awaitable[object]]:
        real = getattr(AbstractConnection, name)

        async def guarded(
            connection: AbstractConnection, *args: object, **options: object
        ) -> object:
            if self.gone.is_set():
                self.refused += 1
                message = "Valkey went away"
                raise ValkeyGoneError(message)
            return await real(connection, *args, **options)

        return guarded


class Blackout:
    """A model that reads the stock, then answers while Valkey goes away for some seconds."""

    def __init__(self, outage: Outage, first: EvalRound, *, seconds: float | None) -> None:
        self._outage, self._first, self._seconds = outage, first, seconds
        self.asked = 0

    async def stream_chat(
        self, context: CallContext, route: ModelRoute, request: ChatRequest
    ) -> AsyncIterator[ChatDelta]:
        self.asked += 1
        said = ("Twenty ", "are ", "left.")
        if self.asked > 1:
            for index, piece in enumerate(said):
                yield ChatDelta(text=piece)
                await asyncio.sleep(0.3)
                if index == 0:
                    self._outage.gone.set()
                elif index == 1 and self._seconds is not None:
                    await asyncio.sleep(self._seconds)
                    self._outage.gone.clear()
        closing = self._first if self.asked == 1 else EvalRound(say="")
        async for delta in ScriptedRounds([closing]).stream_chat(context, route, request):
            yield delta


def broken(*steps: EvalRound | Break) -> tuple[FaultyModel, Callable[[ModelStreams], ModelStreams]]:
    """The faulty model and the double that puts it in the real one's place."""
    model = FaultyModel(steps)

    def double(inner: ModelStreams) -> ModelStreams:
        del inner
        return model

    return model, double


@contextmanager
def failing_tool(
    patch: pytest.MonkeyPatch, name: str, fault: Callable[[], Awaitable[None]]
) -> Iterator[list[str]]:
    """The named tool raises or hangs inside the engine's own guard; its calls are listed."""
    calls: list[str] = []
    execute = ToolRound._execute

    async def faulty(
        self: ToolRound, offered: OfferedTool, arguments: BaseModel, context: ToolContext
    ) -> ToolResult[Any]:
        if offered.spec.name != name:
            return await execute(self, offered, arguments, context)
        calls.append(name)

        async def run(*_: object) -> ToolResult[Any]:
            await fault()
            return ToolResult.failed(ToolErrorCode.FAILED)

        broken_tool = replace(offered, tool=ReadTool(offered.spec, run))
        return await execute(self, broken_tool, arguments, context)

    with patch.context() as patched:
        patched.setattr(ToolRound, "_execute", faulty)
        yield calls
