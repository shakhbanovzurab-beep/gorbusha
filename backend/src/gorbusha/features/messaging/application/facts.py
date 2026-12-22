"""Projections shared by the conversation and message routes (G4.2)."""

from collections import Counter
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any, Final
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.files.contracts.held_objects import ObjectLink
from gorbusha.features.messaging.infrastructure.records import (
    ConversationRead,
    Message,
    MessageAttachment,
    MessageReaction,
)
from gorbusha.features.messaging.infrastructure.sealing import BodySeal
from gorbusha.features.workspaces.contracts.batches import PUBLIC_ACCOUNTS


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
    delivered: bool
    revision: int
    reply_to: UUID | None
    forwarded_from: str | None
    edited_at: datetime | None
    reactions: dict[str, int] = field(default_factory=dict)
    my_reaction: str | None = None
    # Кто что поставил: кадр уходит обеим сторонам, и «моя» реакция у каждой своя.
    reacted_by: dict[str, str] = field(default_factory=dict)
    attachments: tuple[AttachmentFacts, ...] = ()


@dataclass(frozen=True, slots=True)
class MessagePageFacts:
    items: tuple[MessageFacts, ...]
    next_cursor: str | None
    # Ревизия беседы, прочитанная до сообщений: с неё клиент спрашивает изменения.
    revision: int = 0


@dataclass(frozen=True, slots=True)
class PeerMarks:
    """How far the other account has received and read the conversation."""

    read: int
    delivered: int


NO_MARKS: Final = PeerMarks(0, 0)


@dataclass(frozen=True, slots=True)
class MessageScope:
    """The reader and the conversation a message page belongs to."""

    org_id: UUID
    user_id: UUID
    conversation_id: UUID
    peer: PeerMarks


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


async def message_facts(
    session: AsyncSession,
    ports: PortDirectory,
    rows: list[Message],
    scope: MessageScope,
    seal: BodySeal,
) -> tuple[MessageFacts, ...]:
    """Messages with sender names, reactions, read receipts and attachment links."""
    if not rows:
        return ()
    ids = [row.id for row in rows]
    accounts = await ports.get(PUBLIC_ACCOUNTS).public_accounts(
        session, {row.sender_org_id for row in rows}
    )
    reactions = await _reactions(session, ids)
    reader = str(scope.user_id)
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
            sender_name=(accounts[row.sender_org_id].name if row.sender_org_id in accounts else ""),
            at=row.created_at,
            kind=row.kind,
            body=seal.open_body(row.body, row.sealed_body),
            read=(scope.peer.read if row.sender_org_id == scope.org_id else my_read) >= row.seq,
            delivered=row.sender_org_id != scope.org_id or scope.peer.delivered >= row.seq,
            revision=row.revision,
            reply_to=row.reply_to_id,
            forwarded_from=row.forwarded_from,
            edited_at=row.edited_at,
            reactions=dict(Counter(reactions.get(row.id, {}).values())),
            my_reaction=reactions.get(row.id, {}).get(reader),
            reacted_by=reactions.get(row.id, {}),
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


async def peer_marks(
    session: AsyncSession, conversation_ids: Collection[UUID], org_id: UUID
) -> dict[UUID, PeerMarks]:
    """The other account's receipts by conversation; what it read it has also received."""
    if not conversation_ids:
        return {}
    rows = await session.execute(
        select(
            ConversationRead.conversation_id,
            func.max(ConversationRead.last_read_seq),
            func.max(ConversationRead.last_delivered_seq),
        )
        .where(
            ConversationRead.conversation_id.in_(conversation_ids),
            ConversationRead.org_id != org_id,
        )
        .group_by(ConversationRead.conversation_id)
    )
    return {found: PeerMarks(read, max(read, delivered)) for found, read, delivered in rows}


async def message_scope(
    session: AsyncSession, conversation_id: UUID, org_id: UUID, user_id: UUID
) -> MessageScope:
    """The reader's scope with the other side's receipts."""
    marks = await peer_marks(session, (conversation_id,), org_id)
    return MessageScope(org_id, user_id, conversation_id, marks.get(conversation_id, NO_MARKS))


async def _reactions(session: AsyncSession, ids: list[UUID]) -> dict[UUID, dict[str, str]]:
    """Each message's emoji by the person who put it, in the order they were put."""
    rows = await session.scalars(
        select(MessageReaction)
        .where(MessageReaction.message_id.in_(ids))
        .order_by(MessageReaction.created_at, MessageReaction.user_id)
    )
    found: dict[UUID, dict[str, str]] = {}
    for row in rows:
        found.setdefault(row.message_id, {})[str(row.user_id)] = row.emoji
    return found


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
