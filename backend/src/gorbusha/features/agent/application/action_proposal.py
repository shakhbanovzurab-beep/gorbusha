"""A write the model calls, proposed as a card for the person to decide (Leo §5.3, §8.4).

The write's slice plans it — freezing the exact targets and the data its `execute` reads back,
or refusing with a typed error the model can act on — and previews it for the card. The card's
friction follows AG-D7's rule: a warning, approved on the screen only, when the run read text
someone else wrote or the write cannot be undone, raised by a bound judge (decisions'
`action.friction`) when it asks for more. One transaction stores the action as
`proposed` with its nonce, its hour and the space the change goes to, audits the proposal and
renders its card in the person's language; a preview its slice has no words for is refused,
since no card could show it. Nothing is written to the slice's data until the person approves.
A call that sends data out of a tainted run is proposed the same way, its card worded from
its arguments by its tool's one wording (`egress_calls`). A reversible write of a turn whose
card would ask for no care is stored already approved, `auto`, when the person lets Leo make
such changes itself (ADR 0098 LO-D1): the same transaction audits the proposal and the
approval, and the run carries it out at once (`auto_actions`).
"""

import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Final
from uuid import UUID

import structlog
from pydantic import BaseModel, JsonValue
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from gorbusha.core.agent_tools.bindings import ReadTool, WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolError, ToolErrorCode
from gorbusha.core.agent_tools.spec import Reversibility
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.ids import new_id
from gorbusha.features.agent.application.action_cards import ActionCards
from gorbusha.features.agent.application.action_rows import AuditEntry, audit
from gorbusha.features.agent.application.auto_actions import AutoActions, Carried
from gorbusha.features.agent.application.egress_calls import egress_item
from gorbusha.features.agent.application.friction_judging import FrictionJudging
from gorbusha.features.agent.application.run_work import RunWork
from gorbusha.features.agent.application.turn_task import TurnPayload
from gorbusha.features.agent.domain.action_items import ActionItem, item_of, redacted
from gorbusha.features.agent.domain.actions import (
    NONCE_BYTES,
    ActionStatus,
    ApprovedVia,
    AuditEvent,
    ProposalOrigin,
    expires_at,
)
from gorbusha.features.agent.domain.autonomy import runs_at_once
from gorbusha.features.agent.domain.friction import friction_rule
from gorbusha.features.agent.infrastructure.run_records import AgentActionRecord

log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class Leeway:
    """What a call may become: a change made at once when `autonomy` allows it, a card when
    `card_allowed` says none waits yet; `origin_key` makes a retried call find its action."""

    autonomy: bool = False
    card_allowed: bool = True
    origin_key: str | None = None


# Без особых условий: карточка, как прежде.
CARD: Final = Leeway()


@dataclass(frozen=True, slots=True)
class Proposed:
    """The stored action, its one item and its card; `auto` when it was stored approved."""

    record: AgentActionRecord
    item: ActionItem
    card: dict[str, JsonValue]
    auto: bool = False


class ActionProposer:
    """Turns a model's write call into a stored proposal."""

    def __init__(
        self,
        transactions: Transactions,
        cards: ActionCards,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        judging: FrictionJudging | None = None,
    ) -> None:
        self._transactions = transactions
        self._cards = cards
        self._clock = clock
        self._judging = judging
        self._auto = AutoActions(transactions, cards, clock)

    async def propose(
        self,
        write: WriteTool[Any, Any],
        arguments: BaseModel,
        context: ToolContext,
        run: tuple[TurnPayload, RunWork],
        leeway: Leeway = CARD,
    ) -> Proposed | ToolError | None:
        """The stored proposal — approved at once when `autonomy` lets this one run without a
        card — or the slice's refusal to plan it; None, storing nothing, when it needs a card
        and `card_allowed` says one already waits."""
        spec = write.spec
        planned = await write.plan(arguments, context)
        if isinstance(planned, ToolError):
            return planned
        preview = await write.preview(planned, context)
        if self._cards.wording(spec.name, preview.key) is None:
            log.error("Превью записи Leo без формулировки", tool=spec.name, key=preview.key)
            return ToolError(ToolErrorCode.FAILED)
        reversibility = spec.reversibility or Reversibility.REVERSIBLE
        item = ActionItem(
            tool=spec.name, targets=planned.targets, plan=dict(planned.data),
            fields=redacted(arguments.model_dump(mode="json")), preview_key=preview.key,
            preview_params=dict(preview.params), reversibility=reversibility.value,
        )  # fmt: skip
        return await self._stored(item, planned.org_id, run, leeway)

    async def carry_out(
        self, proposed: Proposed, write: WriteTool[Any, Any], context: ToolContext
    ) -> Carried:
        """A change stored approved, carried out within the run."""
        return await self._auto.carry_out(proposed.record, write, context)

    async def propose_call(
        self,
        tool: ReadTool[Any, Any],
        arguments: BaseModel,
        call_id: str,
        run: tuple[TurnPayload, RunWork],
        leeway: Leeway = CARD,
    ) -> Proposed | ToolError | None:
        """The stored proposal of a call that sends data out, worded from its arguments; None
        when a card already waits."""
        item = egress_item(tool.spec, arguments, call_id)
        if item is None:
            log.error("Вызов наружу без формулировки карточки", tool=tool.spec.name)
            return ToolError(ToolErrorCode.FAILED)
        # Вызов наружу Leo сам не делает никогда: он только ждёт карточки.
        return await self._stored(
            item, None, run, Leeway(card_allowed=leeway.card_allowed, origin_key=leeway.origin_key)
        )

    async def reuse(self, origin_key: str, run: tuple[TurnPayload, RunWork]) -> Proposed | None:
        """The action already stored for this call of this run, if a retry finds it."""
        payload, _ = run
        action = AgentActionRecord
        async with self._transactions.begin(payload.scope(), read_only=True) as session:
            record = await session.scalar(
                select(action).where(
                    action.user_id == payload.user_id,
                    action.origin == ProposalOrigin.TURN.value,
                    action.origin_key == origin_key,
                )
            )
            if record is None:
                return None
            (card,) = await self._cards.cards(session, [record])
        items = tuple(item_of(raw) for raw in record.items)
        if not items:
            return None
        auto = record.approved_via == ApprovedVia.AUTO.value
        return Proposed(record, items[0], card, auto=auto)

    async def _stored(
        self,
        item: ActionItem,
        org_id: UUID | None,
        run: tuple[TurnPayload, RunWork],
        leeway: Leeway,
    ) -> Proposed | None:
        """The action stored as `proposed` — or `approved` by Leo itself — audited, with its
        card; None when it needs a card and none is allowed now."""
        payload, work = run
        # Карточка говорит, подозрителен ли прогон: суждения о прочитанном дожидаемся здесь.
        await work.settle_judgements()
        origin_key = leeway.origin_key
        action_id = new_id()
        if self._judging is None:
            friction = friction_rule(work.taint, Reversibility(item.reversibility))
        else:
            friction = await self._judging.friction(item, org_id, run, action_id)
        reversibility = Reversibility(item.reversibility)
        auto = runs_at_once(reversibility, friction, ProposalOrigin.TURN, autonomy=leeway.autonomy)
        if not auto and not leeway.card_allowed:
            return None
        now = self._clock()
        status = ActionStatus.APPROVED if auto else ActionStatus.PROPOSED
        record = AgentActionRecord(
            id=action_id, user_id=payload.user_id, org_id=org_id,
            thread_id=payload.thread_id, run_id=payload.run_id, message_id=payload.reply_id,
            origin=ProposalOrigin.TURN.value, origin_key=origin_key,
            status=status.value, nonce=secrets.token_urlsafe(NONCE_BYTES),
            items=[item.stored()],
            friction=int(friction),
            taint=int(work.taint), taint_sources=list(work.taint_sources), not_before=None,
            expires_at=expires_at(now, ProposalOrigin.TURN), created_at=now, updated_at=now,
            approved_at=now if auto else None,
            approved_via=ApprovedVia.AUTO.value if auto else None,
        )  # fmt: skip
        try:
            async with self._transactions.begin(payload.scope()) as session:
                session.add(record)
                await session.flush()
                entry = AuditEntry(AuditEvent.PROPOSED, tool=item.tool, targets=len(item.targets))
                audit(session, record, entry, now)
                if auto:
                    audit(
                        session,
                        record,
                        AuditEntry(AuditEvent.APPROVED, via=ApprovedVia.AUTO.value),
                        now,
                    )
                (card,) = await self._cards.cards(session, [record])
        except IntegrityError:
            if origin_key is None:
                raise
            existing = await self.reuse(origin_key, run)
            if existing is None:
                raise
            return existing
        return Proposed(record, item, card, auto=auto)
