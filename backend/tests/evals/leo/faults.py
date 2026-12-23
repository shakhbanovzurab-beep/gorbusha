"""Failures put into a turn on purpose: what the model stream, or a tool, does wrong."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import Any

import pytest
from pydantic import BaseModel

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
