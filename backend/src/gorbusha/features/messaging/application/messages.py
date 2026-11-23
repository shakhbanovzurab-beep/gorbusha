"""Sending, reading and acting on messages (G4.2)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import Select, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.messaging.application.conversations import Actor
from gorbusha.features.messaging.application.facts import (
    MessageFacts,
    MessagePageFacts,
    MessageScope,
    find_conversation,
    message_facts,
    peer_read,
)
from gorbusha.features.messaging.contracts.events import MessageSent
from gorbusha.features.messaging.domain.messages import (
    MessageBodyError,
    MessageKind,
    content_of,
    editable,
)
from gorbusha.features.messaging.infrastructure.records import (
    Conversation,
    ConversationBlock,
    ConversationRead,
    Message,
    MessageReaction,
)

MAX_LIMIT = 100
DEFAULT_LIMIT = 50


@dataclass(frozen=True, slots=True)
class IncomingMessage:
    """What a send carries; attachments join in G4.3."""

    client_id: str
    kind: MessageKind
    body: dict[str, object]
    reply_to: UUID | None = None
    forwarded_from: str | None = None
    files: int = 0


@dataclass(frozen=True, slots=True)
class MessagePage:
    """The history request's bounds."""

    after_seq: int | None = None
    before_seq: int | None = None
    limit: int = DEFAULT_LIMIT


class Messages:
    """The conversation's history and every action on a message."""

    def __init__(
        self, transactions: HomeTransactions, ports: PortDirectory, outbox: EventOutbox
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._outbox = outbox

    async def history(
        self, actor: Actor, conversation_id: UUID, page: MessagePage
    ) -> MessagePageFacts:
        """Up to `limit` messages around `after_seq` or `before_seq`, oldest first."""
        limit = max(1, min(page.limit, MAX_LIMIT))
        async with self._transactions.begin(
            TenancyScope(actor.home, actor.user_id, actor.org_id), read_only=True
        ) as session:
            await find_conversation(session, actor.org_id, conversation_id)
            peer = await peer_read(session, conversation_id, actor.org_id)
            statement = select(Message).where(
                Message.conversation_id == conversation_id,
                Message.deleted_at.is_(None),
            )
            if page.after_seq is not None:
                statement = statement.where(Message.seq > page.after_seq)
                rows, cursor = await _newer(session, statement, limit)
            else:
                if page.before_seq is not None:
                    statement = statement.where(Message.seq < page.before_seq)
                rows, cursor = await _older(session, statement, limit)
            facts = await message_facts(
                session,
                self._ports,
                rows,
                MessageScope(actor.org_id, actor.user_id, conversation_id, peer),
            )
        return MessagePageFacts(facts, cursor)

    async def send(
        self, actor: Actor, conversation_id: UUID, incoming: IncomingMessage
    ) -> MessageFacts:
        """Append a message; a repeat of the same client id returns the message it made."""
        try:
            content = content_of(incoming.kind, incoming.body, incoming.files)
        except MessageBodyError as error:
            raise AppError("message_body_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
        async with self._transactions.begin(
            TenancyScope(actor.home, actor.user_id, actor.org_id)
        ) as session:
            row = await find_conversation(session, actor.org_id, conversation_id, lock=True)
            if await _blocked(session, conversation_id):
                raise AppError("conversation_blocked", HTTPStatus.FORBIDDEN)
            existing = await session.scalar(
                select(Message).where(
                    Message.conversation_id == conversation_id,
                    Message.sender_user_id == actor.user_id,
                    Message.client_id == incoming.client_id,
                )
            )
            if existing is not None:
                return await self._one(session, actor, existing)
            if incoming.reply_to is not None:
                await _reply(session, conversation_id, incoming.reply_to)
            at = datetime.now(UTC)
            message = Message(
                id=new_id(),
                conversation_id=conversation_id,
                store_org_id=row.store_org_id,
                supplier_org_id=row.supplier_org_id,
                sender_org_id=actor.org_id,
                sender_user_id=actor.user_id,
                seq=row.last_seq + 1,
                client_id=incoming.client_id,
                kind=content.kind.value,
                body=content.body,
                reply_to_id=incoming.reply_to,
                forwarded_from=incoming.forwarded_from,
                created_at=at,
            )
            session.add(message)
            row.last_seq = message.seq
            row.last_message_at = at
            row.last_message_kind = message.kind
            row.last_message_text = content.preview
            row.last_message_sender_org_id = actor.org_id
            row.updated_at = at
            await _mark_read(session, row, actor, message.seq)
            await session.flush()
            await self._outbox.add(
                session,
                MessageSent(
                    message_id=message.id,
                    conversation_id=conversation_id,
                    store_org_id=row.store_org_id,
                    supplier_org_id=row.supplier_org_id,
                    sender_org_id=actor.org_id,
                    sender_user_id=actor.user_id,
                    seq=message.seq,
                    kind=message.kind,
                    sent_at=at,
                ),
            )
            return await self._one(session, actor, message)

    async def edit(
        self, actor: Actor, conversation_id: UUID, message_id: UUID, text: str
    ) -> MessageFacts:
        """Change the text of the author's own message within the hour."""
        async with self._transactions.begin(
            TenancyScope(actor.home, actor.user_id, actor.org_id)
        ) as session:
            row = await find_conversation(session, actor.org_id, conversation_id)
            message = await _message(session, conversation_id, message_id)
            if message.sender_user_id != actor.user_id:
                raise AppError("message_not_found", HTTPStatus.NOT_FOUND)
            at = datetime.now(UTC)
            if not editable(message.kind, message.created_at, message.deleted_at, at):
                raise AppError("message_not_editable", HTTPStatus.CONFLICT)
            if not text.strip() or len(text) > 10_000:
                raise AppError("message_body_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
            message.body = {"text": text}
            message.edited_at = at
            if message.seq == row.last_seq:
                row.last_message_text = text[:200]
            return await self._one(session, actor, message)

    async def delete(
        self, actor: Actor, conversation_id: UUID, ids: list[UUID], *, single: bool = False
    ) -> None:
        """Hide the author's own messages; their files go back to files in G4.3."""
        wanted = list(dict.fromkeys(ids))
        if not wanted:
            raise AppError("message_not_found", HTTPStatus.NOT_FOUND)
        async with self._transactions.begin(
            TenancyScope(actor.home, actor.user_id, actor.org_id)
        ) as session:
            row = await find_conversation(session, actor.org_id, conversation_id, lock=True)
            removed = list(
                await session.scalars(
                    update(Message)
                    .where(
                        Message.conversation_id == conversation_id,
                        Message.sender_user_id == actor.user_id,
                        Message.id.in_(wanted),
                        Message.deleted_at.is_(None),
                    )
                    .values(deleted_at=datetime.now(UTC))
                    .returning(Message.id)
                )
            )
            if single and not removed:
                raise AppError("message_not_found", HTTPStatus.NOT_FOUND)
            if row.pinned_message_id in removed:
                row.pinned_message_id = None
            if removed:
                await _refresh_last(session, row)

    async def react(
        self, actor: Actor, conversation_id: UUID, message_id: UUID, emoji: str
    ) -> MessageFacts:
        """Put the person's emoji on a message, or take the same one back."""
        chosen = emoji.strip()
        if not 1 <= len(chosen) <= 32:
            raise AppError("reaction_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        async with self._transactions.begin(
            TenancyScope(actor.home, actor.user_id, actor.org_id)
        ) as session:
            row = await find_conversation(session, actor.org_id, conversation_id)
            message = await _message(session, conversation_id, message_id)
            record = await session.get(MessageReaction, (message_id, actor.user_id))
            if record is not None and record.emoji == chosen:
                await session.delete(record)
            elif record is not None:
                record.emoji = chosen
            else:
                session.add(
                    MessageReaction(
                        message_id=message_id,
                        user_id=actor.user_id,
                        conversation_id=conversation_id,
                        store_org_id=row.store_org_id,
                        supplier_org_id=row.supplier_org_id,
                        org_id=actor.org_id,
                        emoji=chosen,
                    )
                )
            return await self._one(session, actor, message)

    async def pin(self, actor: Actor, conversation_id: UUID, message_id: UUID) -> UUID | None:
        """Pin the message above the chat, or unpin it when it is already pinned."""
        async with self._transactions.begin(
            TenancyScope(actor.home, actor.user_id, actor.org_id)
        ) as session:
            row = await find_conversation(session, actor.org_id, conversation_id, lock=True)
            await _message(session, conversation_id, message_id)
            row.pinned_message_id = None if row.pinned_message_id == message_id else message_id
            return row.pinned_message_id

    async def _one(self, session: AsyncSession, actor: Actor, message: Message) -> MessageFacts:
        peer = await peer_read(session, message.conversation_id, actor.org_id)
        [facts] = await message_facts(
            session,
            self._ports,
            [message],
            MessageScope(actor.org_id, actor.user_id, message.conversation_id, peer),
        )
        return facts


async def _newer(
    session: AsyncSession, statement: Select[Message], limit: int
) -> tuple[list[Message], str | None]:
    rows = list(await session.scalars(statement.order_by(Message.seq.asc()).limit(limit + 1)))
    extra = len(rows) > limit
    rows = rows[:limit]
    return rows, str(rows[-1].seq) if extra and rows else None


async def _older(
    session: AsyncSession, statement: Select[Message], limit: int
) -> tuple[list[Message], str | None]:
    rows = list(await session.scalars(statement.order_by(Message.seq.desc()).limit(limit + 1)))
    extra = len(rows) > limit
    rows = list(reversed(rows[:limit]))
    return rows, str(rows[0].seq) if extra and rows else None


async def _blocked(session: AsyncSession, conversation_id: UUID) -> bool:
    return (
        await session.scalar(
            select(ConversationBlock.conversation_id).where(
                ConversationBlock.conversation_id == conversation_id
            )
        )
        is not None
    )


async def _reply(session: AsyncSession, conversation_id: UUID, reply_to: UUID) -> None:
    found = await session.scalar(
        select(Message.id).where(
            Message.id == reply_to,
            Message.conversation_id == conversation_id,
            Message.deleted_at.is_(None),
        )
    )
    if found is None:
        raise AppError("message_reply_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)


async def _message(session: AsyncSession, conversation_id: UUID, message_id: UUID) -> Message:
    message = await session.scalar(
        select(Message).where(
            Message.id == message_id,
            Message.conversation_id == conversation_id,
            Message.deleted_at.is_(None),
        )
    )
    if message is None:
        raise AppError("message_not_found", HTTPStatus.NOT_FOUND)
    return message


async def _mark_read(session: AsyncSession, row: Conversation, actor: Actor, seq: int) -> None:
    record = await session.get(ConversationRead, (row.id, actor.user_id))
    if record is None:
        session.add(
            ConversationRead(
                conversation_id=row.id,
                user_id=actor.user_id,
                store_org_id=row.store_org_id,
                supplier_org_id=row.supplier_org_id,
                org_id=actor.org_id,
                last_read_seq=seq,
            )
        )
    elif seq > record.last_read_seq:
        record.last_read_seq = seq
        record.updated_at = datetime.now(UTC)


async def _refresh_last(session: AsyncSession, row: Conversation) -> None:
    last = await session.scalar(
        select(Message)
        .where(Message.conversation_id == row.id, Message.deleted_at.is_(None))
        .order_by(Message.seq.desc())
        .limit(1)
    )
    row.last_seq = last.seq if last is not None else 0
    row.last_message_at = last.created_at if last is not None else None
    row.last_message_kind = last.kind if last is not None else None
    row.last_message_text = _preview(last) if last is not None else ""
    row.last_message_sender_org_id = last.sender_org_id if last is not None else None
    row.updated_at = datetime.now(UTC)


def _preview(message: Message) -> str:
    if message.kind == MessageKind.TEXT.value:
        return str(message.body.get("text", ""))[:200]
    if message.kind == MessageKind.LOCATION.value:
        return "Геопозиция"
    caption = str(message.body.get("caption") or "")
    return caption[:200] or {
        "image": "Фото",
        "video": "Видео",
        "document": "Документ",
        "audio": "Голосовое сообщение",
        "video_note": "Видеосообщение",
    }.get(message.kind, "")
