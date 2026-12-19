"""A call in a round that waits for the person — or a change Leo makes itself (Leo §5.3, §7.4;
agent steps 9a, 13b; ADR 0098 LO-D1).

A write waits for a card, and so does a call that sends data out once the run has read text
from outside Gorbusha — except a reversible write of a clean run while the person lets Leo
make such changes itself: it is stored approved and carried out at once, through the same
gateway, and the run goes on with the slice's answer. The person sees each call as a step;
the slice plans and previews a write within its timeout, and a refusal goes back to the
model as a typed error with no card. One card waits at a time: a proposal is stored,
announced by `action.proposed`, and the run pauses after the round; a
second change needing a card is refused until the person decides. A change made at once is
announced settled by `action.updated`. A retried round finds the action its call already
stored by its origin key, so a crash never duplicates a card or a change.
"""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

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
    ONE_CHANGE_CODE,
    duplicate_content,
    error_content,
    one_change,
    read_back,
    step_detail,
)
from gorbusha.features.agent.application.turn_task import Emitter, TurnPayload
from gorbusha.features.agent.domain.actions import ActionStatus
from gorbusha.features.agent.domain.call_keys import call_fingerprint
from gorbusha.features.agent.domain.preferences import Switch
from gorbusha.features.agent.domain.stream import EventKind
from gorbusha.features.agent.domain.threads import StepStatus
from gorbusha.features.agent.infrastructure.prompts import CALL_PROPOSED, PROPOSED
from gorbusha.features.agent.infrastructure.tool_metrics import ToolMetrics

OUTCOME_PROPOSED = "proposed"
OUTCOME_AUTO = "auto"
log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class CallSource:
    """The call's stable origin key and whether this round is replayed from a checkpoint."""

    origin_key: str
    replay: bool = False


@dataclass(frozen=True, slots=True)
class _Opened:
    """A call's step as the person sees it open; `announced` when its event was written."""

    seq: int
    fields: dict[str, JsonValue]
    detail: str | None
    began: float
    announced: bool = True


@dataclass(frozen=True, slots=True)
class PreparedWrite:
    """An auto change ready to carry out, with the step it opened and its targets."""

    call: ToolCall
    tool: WriteTool[Any, Any]
    context: ToolContext
    opened: _Opened
    proposed: Proposed
    origin_key: str

    @property
    def locks(self) -> frozenset[str]:
        """What this change touches: same namespace, space and target serialize."""
        record = self.proposed.record
        namespace = self.tool.spec.name.split(".", 1)[0]
        space = str(record.org_id) if record.org_id is not None else "personal"
        targets = self.proposed.item.targets or ("*",)
        return frozenset(f"{namespace}:{space}:{target}" for target in targets)


class CardProposals:
    """Proposes the calls of one round that wait for the person, and makes the changes Leo
    may make itself."""

    def __init__(
        self,
        parts: tuple[ActionProposer, ToolMetrics, asyncio.Semaphore],
        run: tuple[TurnPayload, RunWork, Emitter],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._proposer, self._metrics, self._bulkhead = parts
        self._payload, self._work, self._emitter = run
        self._clock = clock

    async def reuse(
        self,
        call: ToolCall,
        tool: AgentTool,
        arguments: BaseModel,
        context: ToolContext,
        origin_key: str,
    ) -> PreparedWrite | CallAnswer | None:
        """The action this call already stored on an earlier attempt, if any."""
        existing = await self._proposer.reuse(origin_key, (self._payload, self._work))
        if existing is None:
            return None
        if existing.auto and isinstance(tool, WriteTool):
            self._remember_card(existing.record.id)
            opened = self._opened(tool, arguments, announce=False)
            return PreparedWrite(call, tool, context, opened, existing, origin_key)
        if ActionStatus(existing.record.status) is not ActionStatus.PROPOSED:
            return None
        return await self._waiting(
            call, tool, existing, arguments, opened=self._opened(tool, arguments, announce=False)
        )

    async def prepare(
        self,
        call: ToolCall,
        tool: AgentTool,
        arguments: BaseModel,
        context: ToolContext,
        source: CallSource,
    ) -> PreparedWrite | CallAnswer:
        """Store the call's proposal or prepare its auto change; a refusal as its answer."""
        spec = tool.spec
        fingerprint = call_fingerprint(spec.name, arguments.model_dump(mode="json"))
        if not await self._work.reserve_call(call.call_id, fingerprint):
            log.info("Leo: повторная запись отклонена", tool=spec.name)
            return CallAnswer(call.call_id, spec.name, duplicate_content())
        if source.replay:
            reused = await self.reuse(call, tool, arguments, context, source.origin_key)
            if reused is not None:
                return reused
        return await self._prepare_new(call, tool, arguments, context, source.origin_key)

    async def _prepare_new(
        self,
        call: ToolCall,
        tool: AgentTool,
        arguments: BaseModel,
        context: ToolContext,
        origin_key: str,
    ) -> PreparedWrite | CallAnswer:
        autonomy = self._autonomous(tool, context)
        fingerprint = call_fingerprint(tool.spec.name, arguments.model_dump(mode="json"))
        if self._work.proposed is not None and not autonomy:
            await self._work.release_call(fingerprint)
            return CallAnswer(call.call_id, tool.spec.name, one_change())
        opened = await self._open(tool, arguments)
        async with self._bulkhead:
            proposed = await self._proposed(
                tool, arguments, (call.call_id, context), autonomy, origin_key
            )
        if proposed is None:
            await self._work.release_call(fingerprint)
            await self._close(tool, opened, ONE_CHANGE_CODE)
            return CallAnswer(call.call_id, tool.spec.name, one_change())
        if isinstance(proposed, ToolError):
            await self._work.release_call(fingerprint)
            await self._close(tool, opened, proposed.code.value)
            return CallAnswer(call.call_id, tool.spec.name, error_content(proposed))
        if proposed.auto and isinstance(tool, WriteTool):
            self._remember_card(proposed.record.id)
            return PreparedWrite(call, tool, context, opened, proposed, origin_key)
        return await self._waiting(call, tool, proposed, arguments, opened=opened)

    async def execute(self, prepared: PreparedWrite) -> CallAnswer:
        """Carry an auto change out, close its step and return what the model reads."""
        async with self._bulkhead:
            carried = await self._proposer.carry_out(
                prepared.proposed, prepared.tool, prepared.context
            )
        await self._work.release_reads(prepared.tool.spec.invalidates)
        self._remember_card(carried.record.id)
        if carried.record.id not in self._work.done:
            self._work.done.append(carried.record.id)
        await self._close_prepared(prepared.tool, prepared.opened, carried)
        return CallAnswer(prepared.call.call_id, prepared.tool.spec.name, read_back(carried))

    async def _waiting(
        self,
        call: ToolCall,
        tool: AgentTool,
        proposed: Proposed,
        arguments: BaseModel,
        *,
        opened: _Opened | None = None,
    ) -> CallAnswer:
        """Pause on a card: remember it, close its step and tell the person."""
        if opened is None:
            opened = await self._open(tool, arguments)
        self._work.proposed = proposed.record.id
        self._remember_card(proposed.record.id)
        await self._close(tool, opened, None, OUTCOME_PROPOSED)
        if opened.announced:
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

    def _remember_card(self, card: UUID) -> None:
        """Keep a card id once, in the model's call order."""
        if card not in self._work.cards:
            self._work.cards.append(card)

    def _opened(self, tool: AgentTool, arguments: BaseModel, *, announce: bool) -> _Opened:
        seq = self._work.open_step()
        fields: dict[str, JsonValue] = {"id": f"step-{seq}", "seq": seq, "activity": tool.spec.name}
        return _Opened(seq, fields, step_detail(tool.spec, arguments), self._clock(), announce)

    async def _open(self, tool: AgentTool, arguments: BaseModel) -> _Opened:
        opened = self._opened(tool, arguments, announce=False)
        await self._emitter.emit(EventKind.STEP_STARTED, opened.fields | {"detail": opened.detail})
        return _Opened(opened.seq, opened.fields, opened.detail, opened.began, announced=True)

    async def _close(
        self,
        tool: AgentTool,
        opened: _Opened,
        code: str | None,
        outcome: str | None = None,
    ) -> None:
        """The step's end: done, or failed with its code; counted with its outcome."""
        spec = tool.spec
        seconds = self._clock() - opened.began
        self._metrics.called(spec.toolset, spec.effect.value, code or outcome or "", seconds)
        status = StepStatus.FAILED if code is not None else StepStatus.DONE
        step = Step(opened.seq, spec.name, opened.detail, status.value, int(seconds * 1000), code)
        self._work.steps.append(step)
        if not opened.announced:
            return
        closed = opened.fields | {"duration_ms": step.duration_ms}
        if code is not None:
            await self._emitter.emit(EventKind.STEP_FAILED, closed | {"code": code})
        else:
            await self._emitter.emit(EventKind.STEP_COMPLETED, closed)

    async def _close_prepared(
        self, tool: WriteTool[Any, Any], opened: _Opened, carried: Carried
    ) -> None:
        code = None if carried.succeeded else carried.record.status
        await self._close(tool, opened, code, OUTCOME_AUTO)
        if not opened.announced:
            return
        updated: dict[str, JsonValue] = {"action": carried.card}
        if carried.invalidates:
            updated["invalidates"] = list(carried.invalidates)
        await self._emitter.emit(EventKind.ACTION_UPDATED, updated)

    async def _proposed(
        self,
        tool: AgentTool,
        arguments: BaseModel,
        call: tuple[str, ToolContext],
        autonomy: bool,  # noqa: FBT001 — решение раунда, а не флаг поведения
        origin_key: str,
    ) -> Proposed | ToolError | None:
        """The proposal within the tool's timeout; a slice's failure as a typed error."""
        call_id, context = call
        run = (self._payload, self._work)
        leeway = Leeway(
            autonomy=autonomy, card_allowed=self._work.proposed is None, origin_key=origin_key
        )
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
