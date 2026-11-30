"""Projections shared by the conversation and message routes (G4.2)."""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.files.contracts.held_objects import ObjectLink
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER
from gorbusha.features.messaging.application.presence import PresenceReader
from gorbusha.features.messaging.infrastructure.records import (
    Conversation,
    ConversationBlock,
    ConversationPin,
    ConversationRead,
    Message,
    MessageAttachment,
    MessagePin,
    MessageReaction,
)


@dataclass(frozen=True, slots=True)
class AttachmentFacts:
    id: UUID
    held_id: UUID
    name: str
    content_type: str
    size_bytes: int
    image: bool
    url: str | None


@dataclass(frozen=True, slots=True)
class MessageFacts:
    id: UUID
    client_id: str
    seq: int
    from_me: bool
    sender_org_id: UUID
    sender_user_id: UUID
    sender_name: str
    at: datetime
    kind: str
    body: dict[str, Any]
    read: bool
    reply_to: UUID | None
    forwarded_from: str | None
    edited_at: datetime | None
    reactions: dict[str, int] = field(default_factory=dict)
    my_reaction: str | None = None
    attachments: tuple[AttachmentFacts, ...] = ()


@dataclass(frozen=True, slots=True)
class MessagePageFacts:
    items: tuple[MessageFacts, ...]
    next_cursor: str | None


@dataclass(frozen=True, slots=True)
class MessageScope:
    """The reader and the conversation a message page belongs to."""

    org_id: UUID
    user_id: UUID
    conversation_id: UUID
    peer_read: int


@dataclass(frozen=True, slots=True)
class LastMessageFacts:
    seq: int
    kind: str
    text: str
    at: datetime
    from_me: bool


@dataclass(frozen=True, slots=True)
class CounterpartFacts:
    account_id: UUID
    name: str
    phone: str
    online: bool
    unread: int
    pinned: bool
    blocked: bool


@dataclass(frozen=True, slots=True)
class ConversationFacts:
    id: UUID
    kind: str
    counterpart: CounterpartFacts
    last_message: LastMessageFacts | None
    pinned_message_id: UUID | None
    pinned_message_ids: tuple[UUID, ...]
    pinned: bool
    hidden: bool


def linked(facts: MessageFacts, links: Mapping[UUID, ObjectLink]) -> MessageFacts:
    """The message with the signed links of its attachments filled in."""
    return replace(
        facts,
        attachments=tuple(
            replace(item, url=link.url)
            for item in facts.attachments
            for link in (links.get(item.held_id),)
            if link is not None
        ),
    )


def not_found() -> AppError:
    """No such conversation this account may read."""
    return AppError("conversation_not_found", HTTPStatus.NOT_FOUND)


async def find_conversation(
    session: AsyncSession, org_id: UUID, conversation_id: UUID, *, lock: bool = False
) -> Conversation:
    """The conversation of this account; a missing or foreign one is indistinguishable."""
    statement = select(Conversation).where(
        Conversation.id == conversation_id,
        or_(
            Conversation.store_org_id == org_id,
            Conversation.supplier_org_id == org_id,
        ),
    )
    if lock:
        statement = statement.with_for_update(of=Conversation)
    found = await session.scalar(statement)
    if found is None:
        raise not_found()
    return found


async def conversation_facts(
    session: AsyncSession,
    rows: list[Conversation],
    org_id: UUID,
    user_id: UUID,
    presence: PresenceReader,
) -> tuple[ConversationFacts, ...]:
    """The list's rows with each account's pin, block, hide and unread state."""
    ids = [row.id for row in rows]
    pins = await _pins(session, ids, org_id)
    pinned_messages = await _message_pins(session, ids)
    hidden = await _hidden(session, ids, org_id)
    blocks = await _blocks(session, ids)
    unread = await _unread(session, ids, org_id, user_id)
    online = await presence.online(org_id, {_counterpart(row, org_id) for row in rows})
    return tuple(
        ConversationFacts(
            id=row.id,
            kind=row.kind,
            counterpart=CounterpartFacts(
                account_id=other,
                name=row.store_name if other == row.store_org_id else row.supplier_name,
                phone=row.store_phone if other == row.store_org_id else row.supplier_phone,
                online=online.get(other, False),
                unread=unread.get(row.id, 0),
                pinned=pins.get(row.id, False),
                blocked=blocks.get(row.id, False),
            ),
            last_message=_last(row, org_id),
            pinned_message_id=row.pinned_message_id,
            pinned_message_ids=pinned_messages.get(row.id, ()),
            pinned=pins.get(row.id, False),
            hidden=hidden.get(row.id, False),
        )
        for row in rows
        for other in (_counterpart(row, org_id),)
    )


def _counterpart(row: Conversation, org_id: UUID) -> UUID:
    return row.supplier_org_id if org_id == row.store_org_id else row.store_org_id


def _last(row: Conversation, org_id: UUID) -> LastMessageFacts | None:
    if row.last_message_at is None or row.last_message_kind is None:
        return None
    return LastMessageFacts(
        seq=row.last_seq,
        kind=row.last_message_kind,
        text=row.last_message_text,
        at=row.last_message_at,
        from_me=row.last_message_sender_org_id == org_id,
    )


async def _pins(session: AsyncSession, ids: list[UUID], org_id: UUID) -> dict[UUID, bool]:
    if not ids:
        return {}
    rows = await session.execute(
        select(ConversationPin.conversation_id, ConversationPin.pinned).where(
            ConversationPin.conversation_id.in_(ids), ConversationPin.org_id == org_id
        )
    )
    return {conversation_id: pinned for conversation_id, pinned in rows}


async def _message_pins(session: AsyncSession, ids: list[UUID]) -> dict[UUID, tuple[UUID, ...]]:
    if not ids:
        return {}
    rows = await session.execute(
        select(MessagePin.conversation_id, MessagePin.message_id)
        .where(MessagePin.conversation_id.in_(ids))
        .order_by(MessagePin.conversation_id, MessagePin.position, MessagePin.created_at)
    )
    found: dict[UUID, list[UUID]] = {}
    for conversation_id, message_id in rows:
        found.setdefault(conversation_id, []).append(message_id)
    return {conversation_id: tuple(items) for conversation_id, items in found.items()}


async def _hidden(session: AsyncSession, ids: list[UUID], org_id: UUID) -> dict[UUID, bool]:
    if not ids:
        return {}
    rows = await session.execute(
        select(ConversationPin.conversation_id, ConversationPin.hidden).where(
            ConversationPin.conversation_id.in_(ids), ConversationPin.org_id == org_id
        )
    )
    return {conversation_id: hidden for conversation_id, hidden in rows}


async def _blocks(session: AsyncSession, ids: list[UUID]) -> dict[UUID, bool]:
    if not ids:
        return {}
    rows = await session.scalars(
        select(ConversationBlock.conversation_id).where(ConversationBlock.conversation_id.in_(ids))
    )
    return {conversation_id: True for conversation_id in rows}


async def _reads(session: AsyncSession, ids: list[UUID], user_id: UUID) -> dict[UUID, int]:
    if not ids:
        return {}
    rows = await session.execute(
        select(ConversationRead.conversation_id, ConversationRead.last_read_seq).where(
            ConversationRead.conversation_id.in_(ids), ConversationRead.user_id == user_id
        )
    )
    return {conversation_id: seq for conversation_id, seq in rows}


async def _unread(
    session: AsyncSession, ids: list[UUID], org_id: UUID, user_id: UUID
) -> dict[UUID, int]:
    if not ids:
        return {}
    rows = await session.execute(
        select(Message.conversation_id, func.count())
        .outerjoin(
            ConversationRead,
            and_(
                ConversationRead.conversation_id == Message.conversation_id,
                ConversationRead.user_id == user_id,
            ),
        )
        .where(
            Message.conversation_id.in_(ids),
            Message.sender_org_id != org_id,
            Message.deleted_at.is_(None),
            Message.seq > func.coalesce(ConversationRead.last_read_seq, 0),
        )
        .group_by(Message.conversation_id)
    )
    return {conversation_id: count for conversation_id, count in rows}


async def message_facts(
    session: AsyncSession,
    ports: PortDirectory,
    rows: list[Message],
    scope: MessageScope,
) -> tuple[MessageFacts, ...]:
    """Messages with sender names, reactions, read receipts and attachment links."""
    if not rows:
        return ()
    ids = [row.id for row in rows]
    names = await ports.get(ACCOUNT_PROFILE_READER).names(
        session, {row.sender_user_id for row in rows}
    )
    reactions, mine = await _reactions(session, ids, scope.user_id)
    attachments = await _attachments(session, ids)
    my_read = await session.scalar(
        select(ConversationRead.last_read_seq).where(
            ConversationRead.conversation_id == scope.conversation_id,
            ConversationRead.user_id == scope.user_id,
        )
    )
    my_read = my_read or 0
    return tuple(
        MessageFacts(
            id=row.id,
            client_id=row.client_id,
            seq=row.seq,
            from_me=row.sender_org_id == scope.org_id,
            sender_org_id=row.sender_org_id,
            sender_user_id=row.sender_user_id,
            sender_name=names.get(row.sender_user_id, ""),
            at=row.created_at,
            kind=row.kind,
            body=dict(row.body),
            read=(scope.peer_read >= row.seq)
            if row.sender_org_id == scope.org_id
            else (my_read >= row.seq),
            reply_to=row.reply_to_id,
            forwarded_from=row.forwarded_from,
            edited_at=row.edited_at,
            reactions=reactions.get(row.id, {}),
            my_reaction=mine.get(row.id),
            attachments=tuple(
                AttachmentFacts(
                    id=item.id,
                    held_id=item.held_object_id,
                    name=item.name,
                    content_type=item.content_type,
                    size_bytes=item.size_bytes,
                    image=item.image,
                    url=None,
                )
                for item in attachments.get(row.id, ())
            ),
        )
        for row in rows
    )


async def peer_read(session: AsyncSession, conversation_id: UUID, org_id: UUID) -> int:
    """How far the other account has read; the receipt on the sender's own messages."""
    value = await session.scalar(
        select(func.max(ConversationRead.last_read_seq)).where(
            ConversationRead.conversation_id == conversation_id,
            ConversationRead.org_id != org_id,
        )
    )
    return int(value or 0)


async def _reactions(
    session: AsyncSession, ids: list[UUID], user_id: UUID
) -> tuple[dict[UUID, dict[str, int]], dict[UUID, str]]:
    rows = list(
        await session.scalars(select(MessageReaction).where(MessageReaction.message_id.in_(ids)))
    )
    counts: dict[UUID, dict[str, int]] = {}
    mine: dict[UUID, str] = {}
    for row in rows:
        counts.setdefault(row.message_id, {})[row.emoji] = (
            counts.setdefault(row.message_id, {}).get(row.emoji, 0) + 1
        )
        if row.user_id == user_id:
            mine[row.message_id] = row.emoji
    return counts, mine


async def _attachments(
    session: AsyncSession, ids: list[UUID]
) -> dict[UUID, tuple[MessageAttachment, ...]]:
    rows = list(
        await session.scalars(
            select(MessageAttachment)
            .where(MessageAttachment.message_id.in_(ids))
            .order_by(MessageAttachment.position, MessageAttachment.id)
        )
    )
    grouped: dict[UUID, list[MessageAttachment]] = {}
    for row in rows:
        grouped.setdefault(row.message_id, []).append(row)
    return {key: tuple(value) for key, value in grouped.items()}


def now() -> datetime:
    return datetime.now(UTC)
