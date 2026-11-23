"""A person's support tickets: open, list, read, reply, resolve and rate (G7.2)."""

import base64
import binascii
import re
from collections.abc import Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.port import Disposition, ObjectStorage
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER
from gorbusha.features.support.application.facts import (
    AttachmentFacts,
    IncomingFile,
    MessageFacts,
    ReplyDraft,
    TicketDetailFacts,
    TicketDraft,
    TicketFacts,
    TicketUpdate,
)
from gorbusha.features.support.application.notify import SupportNotifier
from gorbusha.features.support.contracts import SupportReplied, SupportResolved
from gorbusha.features.support.domain.tickets import (
    MAX_ATTACHMENT_BYTES,
    MAX_ATTACHMENTS,
    MAX_BODY,
    MAX_SUBJECT,
    Author,
    Event,
    MessageKind,
    Rating,
    TicketStatus,
    opened_status,
    replied_status,
)
from gorbusha.features.support.infrastructure.records import Attachment, Message, Ticket
from gorbusha.features.workspaces.contracts import ACCOUNT_READER

SAFE_NAME = re.compile(r"[^0-9A-Za-z._-]+")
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


class Tickets:
    """One account's support tickets."""

    def __init__(
        self,
        transactions: HomeTransactions,
        ports: PortDirectory,
        objects: Mapping[Home, ObjectStorage],
        notifier: SupportNotifier,
        outbox: EventOutbox,
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._objects = objects
        self._notifier = notifier
        self._outbox = outbox

    async def list(
        self, home: Home, account_id: UUID, query: TicketQuery
    ) -> tuple[tuple[TicketFacts, ...], str | None]:
        """The account's tickets, newest first, with a keyset cursor."""
        after = _cursor(query.cursor)
        async with self._transactions.begin(
            TenancyScope(home, org_id=account_id), read_only=True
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
            cursor = _encode(shown[-1])
        return tuple(_ticket(row) for row in shown), cursor

    async def create(
        self,
        home: Home,
        account_id: UUID,
        user_id: UUID,
        draft: TicketDraft,
    ) -> TicketDetailFacts:
        """Open a ticket with its first message and the acknowledgement event."""
        subject = _subject(draft.subject)
        body = _body(draft.body)
        _check_files(draft.files)
        ticket_id = new_id()
        stored = await self._store(home, account_id, ticket_id, draft.files)
        try:
            async with self._transactions.begin(TenancyScope(home, user_id, account_id)) as session:
                account = await self._ports.get(ACCOUNT_READER).account(session, account_id)
                profile = await self._ports.get(ACCOUNT_PROFILE_READER).profile(session, user_id)
                number = int(
                    str(await session.scalar(select(func.nextval("support_ticket_number_seq"))))
                )
                now = datetime.now(UTC)
                ticket = Ticket(
                    id=ticket_id,
                    account_id=account_id,
                    account_name="Аккаунт" if account is None else account.name,
                    account_email="" if profile is None or profile.email is None else profile.email,
                    account_plan="free",
                    channel="web",
                    opened_by=user_id,
                    number=number,
                    subject=subject,
                    category=draft.category,
                    status=opened_status(),
                    unread=False,
                    operator_unread=1,
                    last_message=body[:200],
                    last_author=Author.YOU.value,
                    last_message_at=now,
                    created_at=now,
                    updated_at=now,
                )
                session.add(ticket)
                await session.flush()
                message = _message(
                    ticket,
                    _Incoming(
                        user_id,
                        Author.YOU,
                        MessageKind.REPLY,
                        body,
                        now + timedelta(microseconds=1),
                    ),
                )
                session.add(message)
                await session.flush()
                _attachments(session, ticket, message, stored)
                session.add(
                    Message(
                        id=new_id(),
                        ticket_id=ticket.id,
                        account_id=account_id,
                        author=Author.SYSTEM.value,
                        author_user_id=None,
                        author_name=None,
                        kind=MessageKind.REPLY.value,
                        event=Event.ACKNOWLEDGED.value,
                        body="",
                        created_at=now + timedelta(microseconds=2),
                    )
                )
                await self._notifier.acknowledged(session, user_id, number, subject)
            detail = await self.get(home, account_id, ticket_id, mark_read=False)
        except Exception:
            await self._forget(home, stored)
            raise
        return detail

    async def get(
        self, home: Home, account_id: UUID, ticket_id: UUID, *, mark_read: bool = True
    ) -> TicketDetailFacts:
        """One ticket of the account with its visible thread; opening marks it read."""
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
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
            attachments = await _attachments_of(session, [message.id for message in messages])
        return await self._detail(home, ticket, messages, attachments)

    async def reply(
        self,
        home: Home,
        account_id: UUID,
        user_id: UUID,
        ticket_id: UUID,
        draft: ReplyDraft,
    ) -> TicketDetailFacts:
        """Add the person's reply; a resolved ticket reopens and the thread goes back to support."""
        body = _body(draft.body)
        _check_files(draft.files)
        await self._assert_ticket(home, account_id, ticket_id)
        stored = await self._store(home, account_id, ticket_id, draft.files)
        try:
            async with self._transactions.begin(TenancyScope(home, user_id, account_id)) as session:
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
                message = _message(
                    ticket,
                    _Incoming(
                        user_id,
                        Author.YOU,
                        MessageKind.REPLY,
                        body,
                        now + timedelta(microseconds=1),
                    ),
                )
                session.add(message)
                await session.flush()
                _attachments(session, ticket, message, stored)
                if reopened:
                    session.add(_system(ticket, Event.REOPENED, now))
                await self._outbox.add(
                    session,
                    SupportReplied(
                        ticket_id=ticket.id,
                        account_id=account_id,
                        number=ticket.number,
                        author=Author.YOU.value,
                    ),
                )
            detail = await self.get(home, account_id, ticket_id, mark_read=False)
        except Exception:
            await self._forget(home, stored)
            raise
        return detail

    async def update(
        self,
        home: Home,
        account_id: UUID,
        ticket_id: UUID,
        change: TicketUpdate,
    ) -> TicketDetailFacts:
        """Resolve or reopen, rate once, or mark the ticket read or unread."""
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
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
        return await self.get(home, account_id, ticket_id, mark_read=False)

    async def _assert_ticket(self, home: Home, account_id: UUID, ticket_id: UUID) -> None:
        async with self._transactions.begin(
            TenancyScope(home, org_id=account_id), read_only=True
        ) as session:
            ticket = await session.get(Ticket, ticket_id)
            if ticket is None or ticket.account_id != account_id:
                raise not_found()

    async def _store(
        self, home: Home, account_id: UUID, ticket_id: UUID, files: Sequence[IncomingFile]
    ) -> tuple[tuple[str, IncomingFile], ...]:
        stored: list[tuple[str, IncomingFile]] = []
        for file in files:
            key = _key(account_id, ticket_id, file.name)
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
    ) -> TicketDetailFacts:
        urls = await self._urls(home, attachments)
        return TicketDetailFacts(
            ticket=_ticket(ticket),
            messages=tuple(
                _message_facts(message, attachments.get(message.id, ()), urls)
                for message in messages
            ),
        )

    async def _urls(
        self, home: Home, attachments: Mapping[UUID, Sequence[Attachment]]
    ) -> dict[UUID, str]:
        links: dict[UUID, str] = {}
        for rows in attachments.values():
            for row in rows:
                links[row.id] = (
                    await self._objects[home].presign_get(
                        row.object_key, filename=row.name, disposition=Disposition.ATTACHMENT
                    )
                ).url
        return links


def _subject(value: str) -> str:
    text = value.strip()
    if not 1 <= len(text) <= MAX_SUBJECT:
        raise AppError("ticket_subject_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    return text


def _body(value: str) -> str:
    text = value.strip()
    if not 1 <= len(text) <= MAX_BODY:
        raise AppError("ticket_body_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    return text


def _check_files(files: Sequence[IncomingFile]) -> None:
    if len(files) > MAX_ATTACHMENTS:
        raise AppError("too_many_attachments", HTTPStatus.UNPROCESSABLE_ENTITY)
    for file in files:
        if not 1 <= len(file.body) <= MAX_ATTACHMENT_BYTES:
            raise AppError("attachment_too_large", HTTPStatus.UNPROCESSABLE_ENTITY)


@dataclass(frozen=True, slots=True)
class _Incoming:
    """Who wrote a message and what it says."""

    user_id: UUID | None
    author: Author
    kind: MessageKind
    body: str
    now: datetime


def _message(ticket: Ticket, incoming: _Incoming) -> Message:
    return Message(
        id=new_id(),
        ticket_id=ticket.id,
        account_id=ticket.account_id,
        author=incoming.author.value,
        author_user_id=incoming.user_id,
        author_name=None,
        kind=incoming.kind.value,
        body=incoming.body,
        created_at=incoming.now,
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


def _message_facts(
    message: Message,
    attachments: Sequence[Attachment],
    urls: Mapping[UUID, str],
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


def _set_user_status(session: AsyncSession, ticket: Ticket, status: str, now: datetime) -> bool:
    """Apply the person's status; whether the ticket became resolved."""
    if status == TicketStatus.RESOLVED.value:
        if ticket.status == TicketStatus.RESOLVED:
            return False
        ticket.status = TicketStatus.RESOLVED
        session.add(_system(ticket, Event.RESOLVED, now))
        return True
    if status == TicketStatus.OPEN.value:
        if ticket.status == TicketStatus.RESOLVED:
            ticket.status = TicketStatus.OPEN
            session.add(_system(ticket, Event.REOPENED, now))
        return False
    raise AppError("ticket_status_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)


def _key(account_id: UUID, ticket_id: UUID, name: str) -> str:
    safe = SAFE_NAME.sub("_", name.rsplit("/", 1)[-1])[-120:]
    return f"support/{account_id}/{ticket_id}/{new_id().hex}-{safe}"


def not_found() -> AppError:
    return AppError("ticket_not_found", HTTPStatus.NOT_FOUND)


def _encode(position: Ticket) -> str:
    document = TicketPosition(at=position.updated_at, id=position.id).model_dump_json()
    return base64.urlsafe_b64encode(document.encode()).rstrip(b"=").decode("ascii")


def _cursor(token: str | None) -> TicketPosition | None:
    if not token:
        return None
    try:
        decoded = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4))
        return TicketPosition.model_validate_json(decoded)
    except binascii.Error, ValueError:
        raise AppError("invalid_cursor", HTTPStatus.UNPROCESSABLE_ENTITY) from None
