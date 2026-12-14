"""Projections shared by the conversation and message routes (G4.2)."""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any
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
            sender_name=(accounts[row.sender_org_id].name if row.sender_org_id in accounts else ""),
            at=row.created_at,
            kind=row.kind,
            body=seal.open_body(row.body, row.sealed_body),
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
