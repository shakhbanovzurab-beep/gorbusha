"""Row-level reads and writes the message services share (G4.2, ADR 0099).

Every body and preview goes through the seal here, so a sealed and a plain row read the
same and nothing else in the slice touches `body` or `last_message_text` directly.
"""

from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.messaging.application.conversation_models import Actor
from gorbusha.features.messaging.application.facts import (
    MessageFacts,
    message_facts,
    message_scope,
)
from gorbusha.features.messaging.application.message_removals import kept_by
from gorbusha.features.messaging.domain.messages import MessageContent, MessageKind
from gorbusha.features.messaging.infrastructure.records import (
    PREVIEW_MAX,
    Conversation,
    ConversationBlock,
    ConversationRead,
    Message,
    MessageAttachment,
    MessagePin,
)
from gorbusha.features.messaging.infrastructure.sealing import BodySeal


def write_body(message: Message, body: dict[str, object], seal: BodySeal) -> None:
    """Store a message body in the configured form."""
    stored = seal.seal_body(body)
    message.body = stored.body
    message.sealed_body = stored.sealed


def touch(row: Conversation, *messages: Message) -> int:
    """The conversation's next revision, put on the changed messages.

    The caller holds the conversation's lock, so revisions commit in their order and a client
    that asks for changes after N never misses one that commits later with a smaller number.
    """
    row.revision += 1
    for message in messages:
        message.revision = row.revision
    return row.revision


def write_preview(row: Conversation, text: str, seal: BodySeal) -> None:
    """Store the list's one-line preview in the configured form."""
    stored = seal.seal_text(text[:PREVIEW_MAX])
    row.last_message_text = stored.text
    row.last_message_sealed = stored.sealed


def preview_of(message: Message, seal: BodySeal) -> str:
    """The list's line for a stored message, from its opened body."""
    try:
        kind = MessageKind(message.kind)
    except ValueError:
        return ""
    body = seal.open_body(message.body, message.sealed_body)
    if kind is MessageKind.TEXT:
        return str(body.get("text", ""))[:PREVIEW_MAX]
    return MessageContent(kind, body, 0).preview


async def refresh_last(session: AsyncSession, row: Conversation, seal: BodySeal) -> None:
    """Recompute the conversation's last message after a delete."""
    highest = await session.scalar(
        select(func.max(Message.seq)).where(Message.conversation_id == row.id)
    )
    last = await session.scalar(
        select(Message)
        .where(Message.conversation_id == row.id, Message.deleted_at.is_(None))
        .order_by(Message.seq.desc())
        .limit(1)
    )
    # The counter never rewinds: deleted messages still hold their sequence numbers.
    row.last_seq = int(highest or 0)
    row.last_message_at = last.created_at if last is not None else None
    row.last_message_kind = last.kind if last is not None else None
    write_preview(row, preview_of(last, seal) if last is not None else "", seal)
    row.last_message_sender_org_id = last.sender_org_id if last is not None else None
    row.updated_at = datetime.now(UTC)


async def attachment_named(session: AsyncSession, held_id: UUID) -> bool:
    """Whether a held object already belongs to a message."""
    return (
        await session.scalar(
            select(MessageAttachment.id).where(MessageAttachment.held_object_id == held_id)
        )
        is not None
    )


async def pinned_ids(session: AsyncSession, conversation_id: UUID) -> tuple[UUID, ...]:
    """The conversation's pinned messages in the order they were pinned."""
    return tuple(
        await session.scalars(
            select(MessagePin.message_id)
            .where(MessagePin.conversation_id == conversation_id)
            .order_by(MessagePin.position, MessagePin.created_at, MessagePin.message_id)
        )
    )


async def newer(
    session: AsyncSession, statement: Select[Message], limit: int
) -> tuple[list[Message], str | None]:
    """A page after a sequence number, oldest first."""
    rows = list(await session.scalars(statement.order_by(Message.seq.asc()).limit(limit + 1)))
    extra = len(rows) > limit
    rows = rows[:limit]
    return rows, str(rows[-1].seq) if extra and rows else None


async def older(
    session: AsyncSession, statement: Select[Message], limit: int
) -> tuple[list[Message], str | None]:
    """A page before a sequence number (or the newest), oldest first."""
    rows = list(await session.scalars(statement.order_by(Message.seq.desc()).limit(limit + 1)))
    extra = len(rows) > limit
    rows = list(reversed(rows[:limit]))
    return rows, str(rows[0].seq) if extra and rows else None


async def blocked(session: AsyncSession, conversation_id: UUID) -> bool:
    """Whether either side blocked the conversation."""
    return (
        await session.scalar(
            select(ConversationBlock.conversation_id).where(
                ConversationBlock.conversation_id == conversation_id
            )
        )
        is not None
    )


async def check_reply(
    session: AsyncSession, actor: Actor, conversation_id: UUID, reply_to: UUID
) -> None:
    """A reply names a message of the same conversation the account still sees."""
    found = await session.scalar(
        select(Message.id).where(
            Message.id == reply_to,
            Message.conversation_id == conversation_id,
            Message.deleted_at.is_(None),
            kept_by(actor.org_id),
        )
    )
    if found is None:
        raise AppError("message_reply_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)


async def live_message(
    session: AsyncSession, actor: Actor, conversation_id: UUID, message_id: UUID
) -> Message:
    """A message of the conversation the account still sees; otherwise 404."""
    message = await session.scalar(
        select(Message).where(
            Message.id == message_id,
            Message.conversation_id == conversation_id,
            Message.deleted_at.is_(None),
            kept_by(actor.org_id),
        )
    )
    if message is None:
        raise AppError("message_not_found", HTTPStatus.NOT_FOUND)
    return message


async def mark_read(session: AsyncSession, row: Conversation, actor: Actor, seq: int) -> None:
    """The sender has received and read up to their own message."""
    marks = {"last_read_seq": seq, "last_delivered_seq": seq}
    created = insert(ConversationRead).values(
        conversation_id=row.id,
        user_id=actor.user_id,
        store_org_id=row.store_org_id,
        supplier_org_id=row.supplier_org_id,
        org_id=actor.org_id,
        **marks,
    )
    await session.execute(
        created.on_conflict_do_update(
            index_elements=[ConversationRead.conversation_id, ConversationRead.user_id],
            set_={**marks, "updated_at": datetime.now(UTC)},
            where=ConversationRead.last_read_seq < seq,
        )
    )


async def fact_of(
    session: AsyncSession, ports: PortDirectory, seal: BodySeal, actor: Actor, message: Message
) -> MessageFacts:
    """One message as this account sees it."""
    scope = await message_scope(session, message.conversation_id, actor.org_id, actor.user_id)
    [facts] = await message_facts(session, ports, [message], scope, seal)
    return facts
