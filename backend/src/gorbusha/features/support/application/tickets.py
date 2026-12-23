"""A person's support tickets: open, list, read, reply, resolve and rate (G7.2)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.pagination.cursor import CursorCodec
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.support.application.attachments import (
    TicketFiles,
    attach,
    attachments_of,
    check_files,
)
from gorbusha.features.support.application.facts import (
    ReplyDraft,
    TicketDetailFacts,
    TicketDraft,
    TicketFacts,
    TicketUpdate,
)
from gorbusha.features.support.application.notify import SupportNotifier
from gorbusha.features.support.application.thread import (
    checked_body,
    message_facts,
    not_found,
    person_message,
    system_message,
    ticket_facts,
)
from gorbusha.features.support.application.ticket_opening import Opening, open_ticket
from gorbusha.features.support.contracts import SupportReplied, SupportResolved
from gorbusha.features.support.domain.tickets import (
    MAX_SUBJECT,
    Author,
    Event,
    MessageKind,
    Rating,
    TicketStatus,
    replied_status,
)
from gorbusha.features.support.infrastructure.records import Attachment, Message, Ticket

LIMIT = 100


@dataclass(frozen=True, slots=True)
class TicketQuery:
    """The list's status filter and keyset page."""

    status: str = "all"
    limit: int = LIMIT
    cursor: str | None = None


class TicketPosition(BaseModel):
    """The last row's sort key: updated time and id."""

    at: datetime
    id: UUID


CURSOR = CursorCodec("support.tickets", TicketPosition)


class Tickets:
    """One account's support tickets."""

    def __init__(
        self,
        transactions: Transactions,
        ports: PortDirectory,
        objects: ObjectStorage,
        notifier: SupportNotifier,
        outbox: EventOutbox,
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._files = TicketFiles(objects)
        self._notifier = notifier
        self._outbox = outbox

    async def list(
        self, account_id: UUID, query: TicketQuery
    ) -> tuple[tuple[TicketFacts, ...], str | None]:
        """The account's tickets, newest first, with a keyset cursor."""
        after = None if query.cursor is None else CURSOR.decode(query.cursor)
        async with self._transactions.begin(
            TenancyScope(org_id=account_id), read_only=True
        ) as session:
            statement = select(Ticket).where(Ticket.account_id == account_id)
            if query.status == "open":
                statement = statement.where(Ticket.status != TicketStatus.RESOLVED)
            elif query.status == "resolved":
                statement = statement.where(Ticket.status == TicketStatus.RESOLVED)
            if after is not None:
                statement = statement.where(
                    or_(
                        Ticket.updated_at < after.at,
                        and_(Ticket.updated_at == after.at, Ticket.id < after.id),
                    )
                )
            rows = list(
                await session.scalars(
                    statement.order_by(Ticket.updated_at.desc(), Ticket.id.desc()).limit(
                        min(query.limit, LIMIT) + 1
                    )
                )
            )
        shown = rows[: min(query.limit, LIMIT)]
        cursor = None
        if len(rows) > len(shown):
            last = shown[-1]
            cursor = CURSOR.encode(TicketPosition(at=last.updated_at, id=last.id))
        return tuple(ticket_facts(row) for row in shown), cursor

    async def create(
        self, account_id: UUID, user_id: UUID, draft: TicketDraft
    ) -> TicketDetailFacts:
        """Open a ticket with its first message and the acknowledgement event."""
        subject = _subject(draft.subject)
        body = checked_body(draft.body, "ticket_body_invalid")
        check_files(draft.files)
        ticket_id = new_id()
        stored = await self._files.store(account_id, ticket_id, draft.files)
        opening = Opening(ticket_id, account_id, user_id, draft.category, subject, body, stored)
        try:
            async with self._transactions.begin(TenancyScope(user_id, account_id)) as session:
                ticket = await open_ticket(session, self._ports, opening)
                await self._notifier.acknowledged(session, user_id, ticket.number, subject)
            return await self.get(account_id, ticket_id, mark_read=False)
        except Exception:
            await self._files.forget(stored)
            raise

    async def get(
        self, account_id: UUID, ticket_id: UUID, *, mark_read: bool = True
    ) -> TicketDetailFacts:
        """One ticket of the account with its visible thread; opening marks it read."""
        async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
            ticket = await session.get(Ticket, ticket_id)
            if ticket is None or ticket.account_id != account_id:
                raise not_found()
            if mark_read and ticket.unread:
                ticket.unread = False
            messages = list(
                await session.scalars(
                    select(Message)
                    .where(Message.ticket_id == ticket_id, Message.kind == MessageKind.REPLY.value)
                    .order_by(Message.created_at, Message.id)
                )
            )
            attachments = await attachments_of(session, [message.id for message in messages])
        return await self._detail(ticket, messages, attachments)

    async def reply(
        self,
        account_id: UUID,
        user_id: UUID,
        ticket_id: UUID,
        draft: ReplyDraft,
    ) -> TicketDetailFacts:
        """Add the person's reply; a resolved ticket reopens and the thread goes back to support."""
        body = checked_body(draft.body, "ticket_body_invalid")
        check_files(draft.files)
        await self._assert_ticket(account_id, ticket_id)
        stored = await self._files.store(account_id, ticket_id, draft.files)
        try:
            async with self._transactions.begin(TenancyScope(user_id, account_id)) as session:
                ticket = await session.get(Ticket, ticket_id, with_for_update=True)
                if ticket is None or ticket.account_id != account_id:
                    raise not_found()
                now = datetime.now(UTC)
                reopened = ticket.status == TicketStatus.RESOLVED
                ticket.status = replied_status()
                ticket.unread = False
                ticket.operator_unread += 1
                ticket.last_message = body[:200]
                ticket.last_author = Author.YOU.value
                ticket.last_message_at = now
                ticket.updated_at = now
                message = person_message(ticket, user_id, body, now + timedelta(microseconds=1))
                session.add(message)
                await session.flush()
                attach(session, ticket, message, stored)
                if reopened:
                    session.add(system_message(ticket, Event.REOPENED, now))
                await self._outbox.add(
                    session,
                    SupportReplied(
                        ticket_id=ticket.id,
                        account_id=account_id,
                        number=ticket.number,
                        author=Author.YOU.value,
                    ),
                )
            detail = await self.get(account_id, ticket_id, mark_read=False)
        except Exception:
            await self._files.forget(stored)
            raise
        return detail

    async def update(
        self,
        account_id: UUID,
        ticket_id: UUID,
        change: TicketUpdate,
    ) -> TicketDetailFacts:
        """Resolve or reopen, rate once, or mark the ticket read or unread."""
        async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
            ticket = await session.get(Ticket, ticket_id, with_for_update=True)
            if ticket is None or ticket.account_id != account_id:
                raise not_found()
            now = datetime.now(UTC)
            if change.status is not None:
                resolved = _set_user_status(session, ticket, change.status, now)
                if resolved:
                    await self._outbox.add(
                        session,
                        SupportResolved(
                            ticket_id=ticket.id, account_id=account_id, number=ticket.number
                        ),
                    )
            if change.rating is not None:
                if ticket.status != TicketStatus.RESOLVED:
                    raise AppError("ticket_not_resolved", HTTPStatus.CONFLICT)
                if ticket.rating is not None:
                    raise AppError("ticket_rating_taken", HTTPStatus.CONFLICT)
                ticket.rating = Rating(change.rating).value
            if change.unread is not None:
                ticket.unread = change.unread
            ticket.updated_at = now
        return await self.get(account_id, ticket_id, mark_read=False)

    async def _assert_ticket(self, account_id: UUID, ticket_id: UUID) -> None:
        async with self._transactions.begin(
            TenancyScope(org_id=account_id), read_only=True
        ) as session:
            ticket = await session.get(Ticket, ticket_id)
            if ticket is None or ticket.account_id != account_id:
                raise not_found()

    async def _detail(
        self,
        ticket: Ticket,
        messages: Sequence[Message],
        attachments: Mapping[UUID, Sequence[Attachment]],
    ) -> TicketDetailFacts:
        urls = await self._files.links(attachments)
        return TicketDetailFacts(
            ticket=ticket_facts(ticket),
            messages=tuple(
                message_facts(message, attachments.get(message.id, ()), urls)
                for message in messages
            ),
        )


def _subject(value: str) -> str:
    text = value.strip()
    if not 1 <= len(text) <= MAX_SUBJECT:
        raise AppError("ticket_subject_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    return text


def _set_user_status(session: AsyncSession, ticket: Ticket, status: str, now: datetime) -> bool:
    """Apply the person's status; whether the ticket became resolved."""
    if status == TicketStatus.RESOLVED.value:
        if ticket.status == TicketStatus.RESOLVED:
            return False
        ticket.status = TicketStatus.RESOLVED
        session.add(system_message(ticket, Event.RESOLVED, now))
        return True
    if status == TicketStatus.OPEN.value:
        if ticket.status == TicketStatus.RESOLVED:
            ticket.status = TicketStatus.OPEN
            session.add(system_message(ticket, Event.REOPENED, now))
        return False
    raise AppError("ticket_status_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
