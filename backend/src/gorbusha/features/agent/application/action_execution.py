"""An approved action carried out through its slices, once (Leo §8.4 rules 1, 2, 5; step 9a).

An agent worker claims the approved action — one conditional update, so of two deliveries of
the task only one goes on — and applies its items in order. Each item is marked `executing` in
its own commit before its slice is called, then its outcome in the next: the slice applies the
effect once per key `action:index` in its own transaction, with its audit event. A typed refusal
fails the item; a timeout or an unexpected error leaves its outcome unknown, since the effect
may have committed — it is never retried. An approved call out of a tainted run runs once, its
result kept for the epilogue (`egress_calls`). The action ends with its items' honest outcome and
a note in its thread, its paused run goes back to the `agent` queue for the epilogue, and the
cabinet sees the card's end and what to refresh.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import select

from gorbusha.core.agent_tools.bindings import ReadTool, WriteTool
from gorbusha.core.agent_tools.bulk import bulk_counts
from gorbusha.core.agent_tools.catalog import AgentToolCatalog
from gorbusha.core.agent_tools.context import Taint, ToolContext
from gorbusha.core.agent_tools.results import PlannedEffect, ToolResult
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.agent.application.action_cards import invalidated
from gorbusha.features.agent.application.action_rows import (
    AuditEntry,
    audit,
    items_of,
    moved,
    store_items,
)
from gorbusha.features.agent.application.egress_calls import EgressCalls, is_egress
from gorbusha.features.agent.application.paused_runs import PausedRuns
from gorbusha.features.agent.domain.action_items import ActionItem, ItemState
from gorbusha.features.agent.domain.actions import (
    ActionEvent,
    ActionStatus,
    AuditEvent,
    finishing_event,
    item_key,
    transition,
)
from gorbusha.features.agent.infrastructure.action_metrics import ActionMetrics
from gorbusha.features.agent.infrastructure.run_records import AgentActionRecord
from gorbusha.features.agent.infrastructure.thread_records import AgentThreadRecord

TOOL_UNAVAILABLE = "tool_unavailable"
TIMED_OUT = "timeout"
FAILED = "failed"
AUDITED_ENDS = {
    ActionStatus.FAILED: AuditEvent.FAILED,
    ActionStatus.OUTCOME_UNKNOWN: AuditEvent.OUTCOME_UNKNOWN,
}
log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class Claimed:
    """An action this executor won, in its person's scope."""

    record: AgentActionRecord
    scope: TenancyScope


class ActionExecution:
    """Carries out approved actions."""

    def __init__(
        self,
        transactions: Transactions,
        parts: tuple[AgentToolCatalog, PausedRuns, ActionMetrics, EgressCalls],
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = transactions
        self._catalog, self._paused, self._metrics, self._egress = parts
        self._clock = clock

    async def run(self, user_id: UUID, action_id: UUID) -> None:
        """Claim the approved action and carry it out; nothing when another claimed it."""
        scope = TenancyScope(user_id)
        async with self._transactions.begin(scope) as session:
            record = await moved(
                session, action_id, transition(ActionStatus.APPROVED, ActionEvent.CLAIM),
                {"updated_at": self._clock()},
            )  # fmt: skip
            org_id = None if record is None else record.org_id
            if record is not None and org_id is None and record.thread_id is not None:
                org_id = await session.scalar(
                    select(AgentThreadRecord.org_id).where(AgentThreadRecord.id == record.thread_id)
                )
        if record is None:
            return
        await self._paused.tell(record)
        # Карточка помнит пространство, в котором её предложили: запись идёт в нём, не в личном.
        claimed = Claimed(record, TenancyScope(user_id, org_id))
        items = list(items_of(record))
        for index, item in enumerate(items):
            items[index] = item.with_state(ItemState.EXECUTING)
            if not await self._store(claimed, items):
                return
            items[index] = await self._apply(claimed, item, index)
            if not await self._store(claimed, items):
                return
        await self._finish(claimed, items)

    async def _store(self, claimed: Claimed, items: list[ActionItem]) -> bool:
        async with self._transactions.begin(claimed.scope) as session:
            kept = await store_items(session, claimed.record.id, items, self._clock())
        if not kept:
            log.warning("Исполнение действия Leo прервано обходом", action=claimed.record.id)
        return kept

    async def _apply(self, claimed: Claimed, item: ActionItem, index: int) -> ActionItem:
        """The item's outcome: its slice applied it, refused it, or nobody can tell."""
        record = claimed.record
        tool = self._catalog.tool(item.tool)
        if tool is None:
            return item.with_state(ItemState.FAILED, TOOL_UNAVAILABLE)
        context = ToolContext(
            claimed.scope, record.run_id or record.id, self._clock() + tool.spec.timeout,
            Taint(record.taint),
        )  # fmt: skip
        if isinstance(tool, ReadTool) and is_egress(tool.spec):
            return await self._egress.run(tool, item, context)
        if not isinstance(tool, WriteTool):
            return item.with_state(ItemState.FAILED, TOOL_UNAVAILABLE)
        applied, _ = await apply_write(tool, item, context, item_key(str(record.id), index))
        return applied

    async def _finish(self, claimed: Claimed, items: list[ActionItem]) -> None:
        event = ending_event(items)
        now = self._clock()
        async with self._transactions.begin(claimed.scope) as session:
            record = await moved(
                session, claimed.record.id, transition(ActionStatus.EXECUTING, event),
                {"items": [item.stored() for item in items], "updated_at": now},
            )  # fmt: skip
            if record is None:
                return
            ended = ActionStatus(record.status)
            if ended in AUDITED_ENDS:
                code = next((item.code for item in items if item.code), None)
                audit(session, record, AuditEntry(AUDITED_ENDS[ended], code=code), now)
            settled = await self._paused.settle(session, record)
        self._metrics.decided(record.origin, ended.value)
        if record.approved_at is not None:
            waited = (now - record.approved_at).total_seconds()
            self._metrics.ended_after_approval(record.status, waited)
        changed = invalidated(self._catalog, items)
        await self._paused.tell(record, settled, changed)


def ending_event(items: list[ActionItem]) -> ActionEvent:
    """The action's end from its items; a partial bulk report makes the action partial too."""
    event = finishing_event([item.outcome for item in items])
    if event is not ActionEvent.SUCCEED:
        return event
    counts = [
        found
        for item in items
        if item.state is ItemState.SUCCEEDED and (found := bulk_counts(item.output)) is not None
    ]
    if not any(failed for _, _, failed in counts):
        return event
    if all(succeeded == 0 for _, succeeded, _ in counts):
        return ActionEvent.FAIL
    return ActionEvent.SUCCEED_PARTLY


async def apply_write(
    tool: WriteTool[Any, Any], item: ActionItem, context: ToolContext, key: str
) -> tuple[ActionItem, ToolResult[Any] | None]:
    """The write applied by its slice once per key, with the slice's answer; the outcome is
    unknown, with no answer, when the call was cut or broke mid-effect."""
    planned = PlannedEffect(item.targets, item.plan)
    try:
        async with asyncio.timeout(tool.spec.timeout.total_seconds()):
            result = await tool.execute(planned, context, key)
    except TimeoutError:
        return item.with_state(ItemState.OUTCOME_UNKNOWN, TIMED_OUT), None
    # Неожиданная ошибка среза: эффект мог зафиксироваться — исход неизвестен, повтора нет.
    except Exception:
        log.exception("Пункт действия Leo упал", tool=item.tool, key=key)
        return item.with_state(ItemState.OUTCOME_UNKNOWN, FAILED), None
    if result.error is not None:
        return item.with_state(ItemState.FAILED, result.error.code.value), result
    output = None if result.output is None else result.output.model_dump(mode="json")
    return replace(item.with_state(ItemState.SUCCEEDED), output=output), result
