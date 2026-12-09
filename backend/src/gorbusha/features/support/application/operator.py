"""The operator inbox: every account's tickets in one place (G7.3)."""

from collections.abc import Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home, active_homes
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.storage.port import Disposition, ObjectStorage
from gorbusha.features.support.application.facts import (
    AttachmentFacts,
    CannedReplyFacts,
    ConversationDetailFacts,
    ConversationFacts,
    ConversationPage,
    IncomingFile,
    MessageFacts,
    TicketFacts,
)
from gorbusha.features.support.application.notify import SupportNotifier
from gorbusha.features.support.application.tickets import _key, not_found
from gorbusha.features.support.contracts import SupportReplied, SupportResolved
from gorbusha.features.support.domain.tickets import (
    MAX_ATTACHMENT_BYTES,
    MAX_ATTACHMENTS,
    MAX_BODY,
    Author,
    Event,
    MessageKind,
    Priority,
    TicketStatus,
    operator_status,
)
from gorbusha.features.support.infrastructure.records import (
    Attachment,
    CannedReply,
    Message,
    Ticket,
)

OPERATOR_ID = "admin"
OPERATOR_NAME = "Поддержка Gorbusha"
LIMIT = 100
PAST = 5


@dataclass(frozen=True, slots=True)
class OperatorQuery:
    """The inbox filters."""

    status: str = "all"
    assignee: str | None = None
    priority: str | None = None
    query: str | None = None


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
    """Reads and writes tickets across both homes as the platform operator."""

    def __init__(
        self,
        transactions: HomeTransactions,
        objects: Mapping[Home, ObjectStorage],
        notifier: SupportNotifier,
        outbox: EventOutbox,
    ) -> None:
        self._transactions = transactions
        self._objects = objects
        self._notifier = notifier
        self._outbox = outbox

    async def list(self, query: OperatorQuery) -> ConversationPage:
        """Every matching ticket of both homes, newest first, with per-status counts."""
        rows: list[Ticket] = []
        counts = {status: 0 for status in ("open", "pending", "resolved", "all")}
        for home in active_homes():
            async with self._transactions.begin(
                TenancyScope(home), read_only=True, operator=True
            ) as session:
                statement = self._filter(select(Ticket), query)
                rows.extend(
                    await session.scalars(
                        statement.order_by(Ticket.updated_at.desc(), Ticket.id.desc()).limit(LIMIT)
                    )
                )
                for status in ("open", "pending", "resolved", "all"):
                    counts[status] += int(
                        await session.scalar(
                            self._filter(select(func.count(Ticket.id)), query, status=status)
                        )
                        or 0
                    )
        rows.sort(key=lambda row: row.updated_at, reverse=True)
        return ConversationPage(
            items=tuple(_conversation(row) for row in rows[:LIMIT]),
            counts=counts,
        )

    async def detail(self, ticket_id: UUID) -> ConversationDetailFacts:
        """One ticket, marking it read for the operator, with notes and earlier tickets."""
        home = await self._home_of(ticket_id)
        async with self._transactions.begin(TenancyScope(home), operator=True) as session:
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
            attachments = await _attachments_of(session, [message.id for message in messages])
            past = list(
                await session.scalars(
                    select(Ticket)
                    .where(Ticket.account_id == ticket.account_id, Ticket.id != ticket.id)
                    .order_by(Ticket.updated_at.desc())
                    .limit(PAST)
                )
            )
        return await self._detail(home, ticket, messages, attachments, past)

    async def find_home(self, ticket_id: UUID) -> Home:
        """The home that holds a ticket; `ticket_not_found` when neither does."""
        return await self._home_of(ticket_id)

    async def reply(
        self, home: Home, ticket_id: UUID, operator: OperatorMessage
    ) -> ConversationDetailFacts:
        """Send a reply to the person or keep an internal note; a reply waits on the person."""
        body = _body(operator.body)
        _check_files(operator.files)
        ticket = await self._ticket(home, ticket_id)
        stored = await self._store(home, ticket, operator.files)
        try:
            async with self._transactions.begin(TenancyScope(home), operator=True) as session:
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
                _attachments(session, row, message, stored)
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
                        ),
                    )
                row.updated_at = now
                if not operator.internal:
                    await session.flush()
        except Exception:
            await self._forget(home, stored)
            raise
        return await self.detail(ticket_id)

    async def update(
        self, home: Home, ticket_id: UUID, change: OperatorChange
    ) -> ConversationDetailFacts:
        """Move the status, assign the ticket or change its priority."""
        async with self._transactions.begin(TenancyScope(home), operator=True) as session:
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
                session.add(_system(row, Event.ASSIGNED, now))
            row.updated_at = now
        return await self.detail(ticket_id)

    async def canned(self) -> tuple[CannedReplyFacts, ...]:
        """The saved answers of the platform."""
        async with self._transactions.begin(
            TenancyScope(Home.EU), read_only=True, operator=True
        ) as session:
            rows = await session.scalars(select(CannedReply).order_by(CannedReply.title))
        return tuple(CannedReplyFacts(row.id, row.title, row.body) for row in rows)

    def _filter(
        self, statement: Select[Any], query: OperatorQuery, status: str | None = None
    ) -> Select[Any]:
        wanted = query.status if status is None else status
        if wanted == "open":
            statement = statement.where(Ticket.status == TicketStatus.OPEN)
        elif wanted == "pending":
            statement = statement.where(Ticket.status == TicketStatus.AWAITING_YOU)
        elif wanted == "resolved":
            statement = statement.where(Ticket.status == TicketStatus.RESOLVED)
        if query.assignee is not None:
            statement = statement.where(Ticket.assignee_id == query.assignee)
        if query.priority is not None:
            statement = statement.where(Ticket.priority == query.priority)
        term = (query.query or "").strip()
        if term:
            like = f"%{term}%"
            statement = statement.where(
                or_(
                    Ticket.subject.ilike(like),
                    Ticket.account_name.ilike(like),
                    Ticket.account_email.ilike(like),
                )
            )
        return statement

    async def _home_of(self, ticket_id: UUID) -> Home:
        for home in active_homes():
            async with self._transactions.begin(
                TenancyScope(home), read_only=True, operator=True
            ) as session:
                if await session.scalar(select(Ticket.id).where(Ticket.id == ticket_id)):
                    return home
        raise not_found()

    async def _ticket(self, home: Home, ticket_id: UUID) -> Ticket:
        async with self._transactions.begin(
            TenancyScope(home), read_only=True, operator=True
        ) as session:
            ticket = await session.get(Ticket, ticket_id)
            if ticket is None:
                raise not_found()
            return ticket

    async def _store(
        self, home: Home, ticket: Ticket, files: Sequence[IncomingFile]
    ) -> tuple[tuple[str, IncomingFile], ...]:
        stored: list[tuple[str, IncomingFile]] = []
        for file in files:
            key = _key(ticket.account_id, ticket.id, file.name)
            await self._objects[home].put(key, file.body, content_type=file.content_type)
            stored.append((key, file))
        return tuple(stored)

    async def _forget(self, home: Home, stored: Sequence[tuple[str, IncomingFile]]) -> None:
        for key, _ in stored:
            with suppress(Exception):
                await self._objects[home].delete(key)

    async def _detail(
        self,
        home: Home,
        ticket: Ticket,
        messages: Sequence[Message],
        attachments: Mapping[UUID, Sequence[Attachment]],
        past: Sequence[Ticket],
    ) -> ConversationDetailFacts:
        urls = {}
        for rows in attachments.values():
            for row in rows:
                urls[row.id] = (
                    await self._objects[home].presign_get(
                        row.object_key, filename=row.name, disposition=Disposition.ATTACHMENT
                    )
                ).url
        return ConversationDetailFacts(
            conversation=_conversation(ticket),
            messages=tuple(
                _message(message, attachments.get(message.id, ()), urls) for message in messages
            ),
            past=tuple(_ticket(row) for row in past),
        )


def _conversation(row: Ticket) -> ConversationFacts:
    return ConversationFacts(
        id=row.id,
        number=row.number,
        subject=row.subject,
        user_id=row.opened_by,
        user_name=row.account_name,
        user_email=row.account_email,
        user_plan=row.account_plan,
        channel=row.channel,
        status=_admin_status(row.status),
        priority=row.priority,
        assignee=row.assignee_id,
        unread_count=_unread_count(row),
        last_message=row.last_message,
        last_author=row.last_author,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _admin_status(status: str) -> str:
    return {
        TicketStatus.OPEN.value: "open",
        TicketStatus.AWAITING_YOU.value: "pending",
        TicketStatus.RESOLVED.value: "resolved",
    }.get(status, "open")


def _unread_count(row: Ticket) -> int:
    return row.operator_unread


def _ticket(row: Ticket) -> TicketFacts:
    return TicketFacts(
        id=row.id,
        number=row.number,
        subject=row.subject,
        category=row.category,
        status=row.status,
        unread=row.unread,
        rating=row.rating,
        last_message=row.last_message,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _message(
    message: Message, attachments: Sequence[Attachment], urls: Mapping[UUID, str]
) -> MessageFacts:
    return MessageFacts(
        id=message.id,
        author=message.author,  # type: ignore[arg-type]
        author_name=message.author_name,
        kind=message.kind,  # type: ignore[arg-type]
        event=message.event,
        body=message.body,
        attachments=tuple(
            AttachmentFacts(
                name=row.name,
                size_bytes=row.size_bytes,
                content_type=row.content_type,
                url=urls.get(row.id),
            )
            for row in attachments
        ),
        created_at=message.created_at,
    )


def _system(ticket: Ticket, event: Event, now: datetime) -> Message:
    return Message(
        id=new_id(),
        ticket_id=ticket.id,
        account_id=ticket.account_id,
        author=Author.SYSTEM.value,
        author_user_id=None,
        author_name=None,
        kind=MessageKind.REPLY.value,
        event=event.value,
        body="",
        created_at=now,
    )


def _attachments(
    session: AsyncSession,
    ticket: Ticket,
    message: Message,
    stored: Sequence[tuple[str, IncomingFile]],
) -> None:
    for key, file in stored:
        session.add(
            Attachment(
                id=new_id(),
                message_id=message.id,
                ticket_id=ticket.id,
                account_id=ticket.account_id,
                name=file.name[:255],
                size_bytes=len(file.body),
                content_type=file.content_type[:255],
                object_key=key,
                created_at=message.created_at,
            )
        )


async def _attachments_of(
    session: AsyncSession, message_ids: Sequence[UUID]
) -> dict[UUID, list[Attachment]]:
    if not message_ids:
        return {}
    rows = list(
        await session.scalars(
            select(Attachment)
            .where(Attachment.message_id.in_(list(message_ids)))
            .order_by(Attachment.created_at, Attachment.id)
        )
    )
    grouped: dict[UUID, list[Attachment]] = {}
    for row in rows:
        grouped.setdefault(row.message_id, []).append(row)
    return grouped


def _set_status(session: AsyncSession, ticket: Ticket, status: str, now: datetime) -> bool:
    wanted = operator_status(status)
    was = ticket.status
    ticket.status = wanted
    if wanted is TicketStatus.RESOLVED and was != TicketStatus.RESOLVED:
        session.add(_system(ticket, Event.RESOLVED, now))
        return True
    if wanted is not TicketStatus.RESOLVED and was == TicketStatus.RESOLVED:
        session.add(_system(ticket, Event.REOPENED, now))
    return False


def _body(value: str) -> str:
    text = value.strip()
    if not 1 <= len(text) <= MAX_BODY:
        raise AppError("message_body_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    return text


def _check_files(files: Sequence[IncomingFile]) -> None:
    if len(files) > MAX_ATTACHMENTS:
        raise AppError("too_many_attachments", HTTPStatus.UNPROCESSABLE_ENTITY)
    for file in files:
        if not 1 <= len(file.body) <= MAX_ATTACHMENT_BYTES:
            raise AppError("attachment_too_large", HTTPStatus.UNPROCESSABLE_ENTITY)
