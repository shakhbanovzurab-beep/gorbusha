"""The operator inbox: every account's tickets in one place (G7.3)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.support.application.attachments import (
    TicketFiles,
    attach,
    attachments_of,
    check_files,
)
from gorbusha.features.support.application.facts import (
    CannedReplyFacts,
    ConversationDetailFacts,
    ConversationPage,
    IncomingFile,
)
from gorbusha.features.support.application.notify import SupportNotifier
from gorbusha.features.support.application.operator_query import (
    OperatorQuery,
    conversation_facts,
    filtered,
)
from gorbusha.features.support.application.thread import (
    checked_body,
    message_facts,
    not_found,
    system_message,
    ticket_facts,
)
from gorbusha.features.support.contracts import SupportReplied, SupportResolved
from gorbusha.features.support.domain.tickets import (
    Author,
    Event,
    MessageKind,
    Priority,
    TicketStatus,
    operator_status,
)
from gorbusha.features.support.infrastructure.records import CannedReply, Message, Ticket

OPERATOR_ID = "admin"
OPERATOR_NAME = "Поддержка Gorbusha"
LIMIT = 100
PAST = 5


@dataclass(frozen=True, slots=True)
class OperatorMessage:
    """What an operator writes: a reply or an internal note, with files."""

    body: str
    internal: bool = False
    files: tuple[IncomingFile, ...] = ()


@dataclass(frozen=True, slots=True)
class OperatorChange:
    """What the operator may change."""

    status: str | None = None
    assignee: str | None = None
    priority: str | None = None


class OperatorTickets:
    """Reads and writes tickets as the platform operator."""

    def __init__(
        self,
        transactions: Transactions,
        objects: ObjectStorage,
        notifier: SupportNotifier,
        outbox: EventOutbox,
    ) -> None:
        self._transactions = transactions
        self._files = TicketFiles(objects)
        self._notifier = notifier
        self._outbox = outbox

    async def list(self, query: OperatorQuery) -> ConversationPage:
        """Every matching ticket, newest first, with per-status counts."""
        rows: list[Ticket] = []
        counts = {status: 0 for status in ("open", "pending", "resolved", "all")}
        async with self._transactions.begin(
            TenancyScope(), read_only=True, operator=True
        ) as session:
            statement = filtered(select(Ticket), query)
            rows.extend(
                await session.scalars(
                    statement.order_by(Ticket.updated_at.desc(), Ticket.id.desc()).limit(LIMIT)
                )
            )
            for status in ("open", "pending", "resolved", "all"):
                counts[status] += int(
                    await session.scalar(
                        filtered(select(func.count(Ticket.id)), query, status=status)
                    )
                    or 0
                )
        rows.sort(key=lambda row: row.updated_at, reverse=True)
        return ConversationPage(
            items=tuple(conversation_facts(row) for row in rows[:LIMIT]),
            counts=counts,
        )

    async def detail(self, ticket_id: UUID) -> ConversationDetailFacts:
        """One ticket, marking it read for the operator, with notes and earlier tickets."""
        async with self._transactions.begin(TenancyScope(), operator=True) as session:
            ticket = await session.get(Ticket, ticket_id, with_for_update=True)
            if ticket is None:
                raise not_found()
            ticket.operator_read_at = datetime.now(UTC)
            ticket.operator_unread = 0
            messages = list(
                await session.scalars(
                    select(Message)
                    .where(Message.ticket_id == ticket_id)
                    .order_by(Message.created_at, Message.id)
                )
            )
            attachments = await attachments_of(session, [message.id for message in messages])
            past = list(
                await session.scalars(
                    select(Ticket)
                    .where(Ticket.account_id == ticket.account_id, Ticket.id != ticket.id)
                    .order_by(Ticket.updated_at.desc())
                    .limit(PAST)
                )
            )
        links = await self._files.links(attachments)
        return ConversationDetailFacts(
            conversation=conversation_facts(ticket),
            messages=tuple(
                message_facts(message, attachments.get(message.id, ()), links)
                for message in messages
            ),
            past=tuple(ticket_facts(row) for row in past),
        )

    async def reply(self, ticket_id: UUID, operator: OperatorMessage) -> ConversationDetailFacts:
        """Send a reply to the person or keep an internal note; a reply waits on the person."""
        body = checked_body(operator.body, "message_body_invalid")
        check_files(operator.files)
        ticket = await self._ticket(ticket_id)
        stored = await self._files.store(ticket.account_id, ticket.id, operator.files)
        try:
            async with self._transactions.begin(TenancyScope(), operator=True) as session:
                row = await session.get(Ticket, ticket_id, with_for_update=True)
                if row is None:
                    raise not_found()
                now = datetime.now(UTC)
                message = Message(
                    id=new_id(),
                    ticket_id=row.id,
                    account_id=row.account_id,
                    author=Author.SUPPORT.value,
                    author_user_id=None,
                    author_name=OPERATOR_NAME,
                    kind=(MessageKind.NOTE if operator.internal else MessageKind.REPLY).value,
                    body=body,
                    created_at=now,
                )
                session.add(message)
                await session.flush()
                attach(session, row, message, stored)
                if not operator.internal:
                    row.status = TicketStatus.AWAITING_YOU
                    row.unread = True
                    row.last_message = body[:200]
                    row.last_author = Author.SUPPORT.value
                    row.last_message_at = now
                    await self._notifier.replied(session, row.opened_by, row.number, row.subject)
                    await self._outbox.add(
                        session,
                        SupportReplied(
                            ticket_id=row.id,
                            account_id=row.account_id,
                            number=row.number,
                            author=Author.SUPPORT.value,
                            opened_by=row.opened_by,
                        ),
                    )
                row.updated_at = now
                if not operator.internal:
                    await session.flush()
        except Exception:
            await self._files.forget(stored)
            raise
        return await self.detail(ticket_id)

    async def update(self, ticket_id: UUID, change: OperatorChange) -> ConversationDetailFacts:
        """Move the status, assign the ticket or change its priority."""
        async with self._transactions.begin(TenancyScope(), operator=True) as session:
            row = await session.get(Ticket, ticket_id, with_for_update=True)
            if row is None:
                raise not_found()
            now = datetime.now(UTC)
            if change.status is not None:
                resolved = _set_status(session, row, change.status, now)
                if resolved:
                    await self._outbox.add(
                        session,
                        SupportResolved(
                            ticket_id=row.id, account_id=row.account_id, number=row.number
                        ),
                    )
            if change.priority is not None:
                row.priority = Priority(change.priority).value
            if change.assignee is not None:
                row.assignee_id = None if change.assignee == "" else change.assignee
                session.add(system_message(row, Event.ASSIGNED, now))
            row.updated_at = now
        return await self.detail(ticket_id)

    async def canned(self) -> tuple[CannedReplyFacts, ...]:
        """The saved answers of the platform."""
        async with self._transactions.begin(
            TenancyScope(), read_only=True, operator=True
        ) as session:
            rows = await session.scalars(select(CannedReply).order_by(CannedReply.title))
        return tuple(CannedReplyFacts(row.id, row.title, row.body) for row in rows)

    async def _ticket(self, ticket_id: UUID) -> Ticket:
        async with self._transactions.begin(
            TenancyScope(), read_only=True, operator=True
        ) as session:
            ticket = await session.get(Ticket, ticket_id)
            if ticket is None:
                raise not_found()
            return ticket


def _set_status(session: AsyncSession, ticket: Ticket, status: str, now: datetime) -> bool:
    wanted = operator_status(status)
    was = ticket.status
    ticket.status = wanted
    if wanted is TicketStatus.RESOLVED and was != TicketStatus.RESOLVED:
        session.add(system_message(ticket, Event.RESOLVED, now))
        return True
    if wanted is not TicketStatus.RESOLVED and was == TicketStatus.RESOLVED:
        session.add(system_message(ticket, Event.REOPENED, now))
    return False
