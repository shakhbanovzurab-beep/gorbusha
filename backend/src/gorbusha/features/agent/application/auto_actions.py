"""A reversible change Leo makes itself, within its run (ADR 0098 LO-D1; Leo §8.4).

The proposer stored the action already approved — `approved_via = 'auto'`, audited like any
approval — so the gateway's one path still holds: one claim (approved → executing), the item
marked `executing` in its own commit before its slice applies it once under its key, then its
outcome and the action's end, each a conditional update. The run does not pause: the model
reads the slice's own answer and goes on, and the person sees the card already settled, with
the data it changed for their screens to re-read. A run cut after the approval leaves the
action to the minute's sweep, like any approved action; one cut mid-effect leaves it
`outcome_unknown`, never retried.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from pydantic import JsonValue

from gorbusha.core.agent_tools.bindings import WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.agent.application.action_cards import ActionCards, invalidated
from gorbusha.features.agent.application.action_execution import AUDITED_ENDS, apply_write
from gorbusha.features.agent.application.action_rows import (
    AuditEntry,
    action_row,
    audit,
    items_of,
    moved,
    store_items,
)
from gorbusha.features.agent.domain.action_items import ActionItem, ItemState
from gorbusha.features.agent.domain.actions import (
    ActionEvent,
    ActionStatus,
    finishing_event,
    item_key,
    transition,
)
from gorbusha.features.agent.infrastructure.run_records import AgentActionRecord


@dataclass(frozen=True, slots=True)
class Carried:
    """The action as it ended, its card, the slice's answer and the data it changed."""

    record: AgentActionRecord
    card: dict[str, JsonValue]
    # Ответ среза модели; None — исход неизвестен или действие забрал обход.
    result: ToolResult[Any] | None
    invalidates: tuple[str, ...]

    @property
    def succeeded(self) -> bool:
        """Whether the change took effect."""
        return self.record.status == ActionStatus.SUCCEEDED.value


class AutoActions:
    """Carries out, within the run, the changes Leo was allowed to make itself."""

    def __init__(
        self,
        transactions: Transactions,
        cards: ActionCards,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._transactions = transactions
        self._cards = cards
        self._clock = clock

    async def carry_out(
        self, record: AgentActionRecord, write: WriteTool[Any, Any], context: ToolContext
    ) -> Carried:
        """Claim or recover the approved action, apply its item once and end it."""
        # Запись идёт в пространстве карточки, как у исполнителя одобренных действий.
        scope = TenancyScope(record.user_id, record.org_id or context.scope.org_id)
        if ActionStatus(record.status) is ActionStatus.APPROVED:
            async with self._transactions.begin(scope) as session:
                claimed = await moved(
                    session, record.id, transition(ActionStatus.APPROVED, ActionEvent.CLAIM),
                    {"updated_at": self._clock()},
                )  # fmt: skip
            if claimed is None:
                async with self._transactions.begin(scope, read_only=True) as session:
                    current = await action_row(session, record.id, record.user_id)
                if current is not None and ActionStatus(current.status) is ActionStatus.EXECUTING:
                    return await self.carry_out(current, write, context)
                return await self._as_stored(record, scope, write)
            record = claimed
        elif ActionStatus(record.status) is ActionStatus.EXECUTING:
            async with self._transactions.begin(scope, read_only=True) as session:
                current = await action_row(session, record.id, record.user_id)
            record = current or record
        else:
            return await self._as_stored(record, scope, write)
        (item,) = items_of(record)
        if item.state in (ItemState.PENDING, ItemState.EXECUTING):
            if item.state is ItemState.PENDING:
                async with self._transactions.begin(scope) as session:
                    started = [item.with_state(ItemState.EXECUTING)]
                    if not await store_items(session, record.id, started, self._clock()):
                        return await self._as_stored(record, scope, write)
                item = started[0]
            call = ToolContext(scope, context.run_id, context.deadline, context.taint)
            applied, result = await apply_write(write, item, call, item_key(str(record.id), 0))
            return await self._finish(record, applied, result, scope)
        # Пункт уже завершён, а действие не успело закрыться: закрываем с его исходом.
        return await self._finish(record, item, self._stored_result(item, write), scope)

    async def _finish(
        self,
        claimed: AgentActionRecord,
        applied: ActionItem,
        result: ToolResult[Any] | None,
        scope: TenancyScope,
    ) -> Carried:
        """The item's outcome and the action's end in one transaction, with its card."""
        now = self._clock()
        event = finishing_event([applied.outcome])
        async with self._transactions.begin(scope) as session:
            ended = await moved(
                session, claimed.id, transition(ActionStatus.EXECUTING, event),
                {"items": [applied.stored()], "updated_at": now},
            )  # fmt: skip
            if ended is None:
                (card,) = await self._cards.cards(session, [claimed])
                return Carried(claimed, card, None, ())
            status = ActionStatus(ended.status)
            if status in AUDITED_ENDS:
                audit(session, ended, AuditEntry(AUDITED_ENDS[status], code=applied.code), now)
            (card,) = await self._cards.cards(session, [ended])
        changed = invalidated(self._cards.catalog, [applied])
        kept = result if applied.state is not ItemState.OUTCOME_UNKNOWN else None
        return Carried(ended, card, kept, changed)

    async def _as_stored(
        self, record: AgentActionRecord, scope: TenancyScope, write: WriteTool[Any, Any]
    ) -> Carried:
        """An action already ended or taken by the sweep, as its card and result read now."""
        async with self._transactions.begin(scope, read_only=True) as session:
            current = await action_row(session, record.id, record.user_id) or record
            (card,) = await self._cards.cards(session, [current])
        items = items_of(current)
        result = self._stored_result(items[0], write) if len(items) == 1 else None
        return Carried(current, card, result, invalidated(self._cards.catalog, items))

    @staticmethod
    def _stored_result(item: ActionItem, write: WriteTool[Any, Any]) -> ToolResult[Any] | None:
        """The slice's stored answer for a finished item, when it has one."""
        if item.state is ItemState.SUCCEEDED and item.output is not None:
            try:
                output = write.spec.output.model_validate(item.output)
            except ValueError:
                return None
            return ToolResult(output)
        if item.state is ItemState.FAILED:
            try:
                code = ToolErrorCode(item.code or ToolErrorCode.FAILED.value)
            except ValueError:
                code = ToolErrorCode.FAILED
            return ToolResult.failed(code)
        return None
