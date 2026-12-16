"""A call in a round that waits for the person — or a change Leo makes itself (Leo §5.3, §7.4;
agent steps 9a, 13b; ADR 0098 LO-D1).

A write waits for a card, and so does a call that sends data out once the run has read text
from outside Gorbusha — except a reversible write of a clean run while the person lets Leo
make such changes itself: it is stored approved and carried out at once, through the same
gateway, and the run goes on with the slice's answer. The person sees each call as a step; a
write's slice plans and previews it within the tool's timeout and the turn's deadline, and a
refusal — arguments the slice cannot plan, a target the person may not touch — goes back to
the model as a typed error it can act on, with no card. One card waits at a time: a proposal
is stored as an action, announced by `action.proposed`, and the run pauses after the round; a
second change that would need a card is refused until the person decides. A change made at
once is announced settled, by `action.updated` with the data it changed.
"""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import structlog
from pydantic import BaseModel, JsonValue

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool, WriteTool
from gorbusha.core.agent_tools.context import Taint, ToolContext
from gorbusha.core.agent_tools.results import ToolError, ToolErrorCode
from gorbusha.core.agent_tools.spec import Reversibility
from gorbusha.core.ai.requests import ToolCall
from gorbusha.features.agent.application.action_proposal import ActionProposer, Leeway, Proposed
from gorbusha.features.agent.application.auto_actions import Carried
from gorbusha.features.agent.application.run_work import CallAnswer, RunWork, Step
from gorbusha.features.agent.application.tool_answers import (
    duplicate_content,
    error_content,
    refusal_content,
    step_detail,
)
from gorbusha.features.agent.application.turn_task import Emitter, TurnPayload
from gorbusha.features.agent.domain.call_keys import call_fingerprint
from gorbusha.features.agent.domain.digests import compact
from gorbusha.features.agent.domain.preferences import Switch
from gorbusha.features.agent.domain.stream import EventKind
from gorbusha.features.agent.domain.threads import StepStatus
from gorbusha.features.agent.infrastructure.autonomy_prompts import DONE, NOT_DONE, UNKNOWN
from gorbusha.features.agent.infrastructure.prompts import CALL_PROPOSED, ONE_CHANGE, PROPOSED
from gorbusha.features.agent.infrastructure.tool_metrics import ToolMetrics

OUTCOME_PROPOSED = "proposed"
OUTCOME_AUTO = "auto"
ONE_CHANGE_CODE = "one_change"
log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class _Opened:
    """A call's step as the person sees it open."""

    seq: int
    fields: dict[str, JsonValue]
    detail: str | None
    began: float


class CardProposals:
    """Proposes the calls of one round that wait for the person, and makes the changes Leo
    may make itself."""

    def __init__(
        self,
        parts: tuple[ActionProposer, ToolMetrics],
        run: tuple[TurnPayload, RunWork, Emitter],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._proposer, self._metrics = parts
        self._payload, self._work, self._emitter = run
        self._clock = clock

    async def answer(
        self,
        call: ToolCall,
        tool: AgentTool,
        arguments: BaseModel,
        context: ToolContext,
    ) -> CallAnswer:
        """What the model reads back for its call: the card is up, the change is made, or why
        neither."""
        spec = tool.spec
        fingerprint = call_fingerprint(spec.name, arguments.model_dump(mode="json"))
        if not await self._work.reserve_call(fingerprint):
            log.info("Leo: повторная запись отклонена", tool=spec.name)
            return CallAnswer(call.call_id, spec.name, duplicate_content())
        autonomy = self._autonomous(tool, context)
        if self._work.proposed is not None and not autonomy:
            await self._work.release_call(fingerprint)
            return CallAnswer(call.call_id, spec.name, _one_change())
        opened = await self._open(tool, arguments)
        proposed = await self._proposed(tool, arguments, (call.call_id, context), autonomy)
        if proposed is None:
            await self._work.release_call(fingerprint)
            await self._close(tool, opened, ONE_CHANGE_CODE)
            return CallAnswer(call.call_id, spec.name, _one_change())
        if isinstance(proposed, ToolError):
            await self._work.release_call(fingerprint)
            await self._close(tool, opened, proposed.code.value)
            return CallAnswer(call.call_id, spec.name, error_content(proposed))
        if proposed.auto and isinstance(tool, WriteTool):
            return await self._made(call, (tool, proposed, context), opened)
        self._work.proposed = proposed.record.id
        self._work.cards.append(proposed.record.id)
        await self._close(tool, opened, None, OUTCOME_PROPOSED)
        await self._emitter.emit(EventKind.ACTION_PROPOSED, {"action": proposed.card})
        waiting = PROPOSED if isinstance(tool, WriteTool) else CALL_PROPOSED
        return CallAnswer(call.call_id, tool.spec.name, waiting)

    def _autonomous(self, tool: AgentTool, context: ToolContext) -> bool:
        """Whether the call may be a change Leo makes itself: a reversible write of a clean run
        while the person's switch is on — the proposer's friction decides the rest."""
        return (
            isinstance(tool, WriteTool)
            and tool.spec.reversibility is Reversibility.REVERSIBLE
            and context.taint is Taint.NONE
            and Switch.AUTONOMY.value in self._payload.switches_on
        )

    async def _made(
        self,
        call: ToolCall,
        change: tuple[WriteTool[Any, Any], Proposed, ToolContext],
        opened: _Opened,
    ) -> CallAnswer:
        """The change carried out at once: its step, its settled card and the slice's answer."""
        tool, proposed, context = change
        carried = await self._proposer.carry_out(proposed, tool, context)
        self._work.cards.append(carried.record.id)
        self._work.done.append(carried.record.id)
        code = None if carried.succeeded else carried.record.status
        await self._close(tool, opened, code, OUTCOME_AUTO)
        updated: dict[str, JsonValue] = {"action": carried.card}
        if carried.invalidates:
            updated["invalidates"] = list(carried.invalidates)
        await self._emitter.emit(EventKind.ACTION_UPDATED, updated)
        return CallAnswer(call.call_id, tool.spec.name, _read_back(carried))

    async def _open(self, tool: AgentTool, arguments: BaseModel) -> _Opened:
        seq = self._work.open_step()
        fields: dict[str, JsonValue] = {"id": f"step-{seq}", "seq": seq, "activity": tool.spec.name}
        detail = step_detail(tool.spec, arguments)
        await self._emitter.emit(EventKind.STEP_STARTED, fields | {"detail": detail})
        return _Opened(seq, fields, detail, self._clock())

    async def _close(
        self, tool: AgentTool, opened: _Opened, code: str | None, outcome: str | None = None
    ) -> None:
        """The step's end: done, or failed with its code; counted with its outcome."""
        spec = tool.spec
        seconds = self._clock() - opened.began
        self._metrics.called(spec.toolset, spec.effect.value, code or outcome or "", seconds)
        status = StepStatus.FAILED if code is not None else StepStatus.DONE
        step = Step(opened.seq, spec.name, opened.detail, status.value, int(seconds * 1000), code)
        self._work.steps.append(step)
        closed = opened.fields | {"duration_ms": step.duration_ms}
        if code is not None:
            await self._emitter.emit(EventKind.STEP_FAILED, closed | {"code": code})
        else:
            await self._emitter.emit(EventKind.STEP_COMPLETED, closed)

    async def _proposed(
        self,
        tool: AgentTool,
        arguments: BaseModel,
        call: tuple[str, ToolContext],
        autonomy: bool,  # noqa: FBT001 — решение раунда, а не флаг поведения
    ) -> Proposed | ToolError | None:
        """The proposal within the tool's timeout; a slice's failure as a typed error."""
        call_id, context = call
        run = (self._payload, self._work)
        leeway = Leeway(autonomy=autonomy, card_allowed=self._work.proposed is None)
        if isinstance(tool, ReadTool):
            return await self._proposer.propose_call(tool, arguments, call_id, run, leeway)
        limit = min(tool.spec.timeout.total_seconds(), context.remaining_seconds())
        try:
            async with asyncio.timeout(max(limit, 0.0)):
                return await self._proposer.propose(tool, arguments, context, run, leeway)
        except TimeoutError:
            return ToolError(ToolErrorCode.TIMEOUT)
        # Сбой среза при планировании — ошибка для модели, не конец хода; стек — в журнал.
        except Exception:
            log.exception("Запись Leo не спланирована", tool=tool.spec.name)
            return ToolError(ToolErrorCode.FAILED)


def _one_change() -> str:
    return refusal_content(ONE_CHANGE_CODE, ONE_CHANGE)


def _read_back(carried: Carried) -> str:
    """What the model reads of a change it made: the slice's answer, its refusal, or that
    nobody can tell."""
    result = carried.result
    if result is None:
        return UNKNOWN
    if result.error is not None:
        return NOT_DONE.format(error=error_content(result.error))
    output = result.output.model_dump(mode="json") if result.output is not None else {}
    return DONE.format(result=compact(output))
