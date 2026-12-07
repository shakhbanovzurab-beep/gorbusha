"""Sending, reading and acting on messages (G4.2)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import Select, delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.files.contracts import UploadPurpose
from gorbusha.features.files.contracts.held_objects import (
    HELD_OBJECTS,
    HeldObject,
    ObjectLink,
)
from gorbusha.features.messaging.application.attachment_releases import (
    MessageAttachmentReleases,
)
from gorbusha.features.messaging.application.conversation_facts import find_conversation
from gorbusha.features.messaging.application.conversation_models import Actor
from gorbusha.features.messaging.application.facts import (
    MessageFacts,
    MessagePageFacts,
    MessageScope,
    linked,
    message_facts,
    peer_read,
)
from gorbusha.features.messaging.application.realtime import MessageTopics
from gorbusha.features.messaging.contracts.events import MessageSent
from gorbusha.features.messaging.domain.messages import (
    MessageBodyError,
    MessageContent,
    MessageKind,
    content_of,
    editable,
)
from gorbusha.features.messaging.infrastructure.records import (
    Conversation,
    ConversationBlock,
    ConversationRead,
    Message,
    MessageAttachment,
    MessagePin,
    MessageReaction,
)
from gorbusha.features.workspaces.contracts import Viewer

MAX_LIMIT = 100
DEFAULT_LIMIT = 50
MAX_PINS = 50


@dataclass(frozen=True, slots=True)
class FromUpload:
    """The sender's ready `message_attachment` upload."""

    upload_id: UUID


@dataclass(frozen=True, slots=True)
class FromFile:
    """A File Manager file the sender may read, held on its object."""

    file_id: UUID


type AttachmentSource = FromUpload | FromFile


@dataclass(frozen=True, slots=True)
class IncomingMessage:
    """What a send carries."""

    client_id: str
    kind: MessageKind
    body: dict[str, object]
    reply_to: UUID | None = None
    forwarded_from: str | None = None
    attachments: tuple[AttachmentSource, ...] = ()


@dataclass(frozen=True, slots=True)
class NewMessage:
    """The conversation and the pieces of one send."""

    row: Conversation
    content: MessageContent
    incoming: IncomingMessage
    held: list[HeldObject]


@dataclass(frozen=True, slots=True)
class MessagePage:
    """The history request's bounds."""

    after_seq: int | None = None
    before_seq: int | None = None
    limit: int = DEFAULT_LIMIT


class Messages:
    """The conversation's history and every action on a message."""

    def __init__(
        self,
        transactions: HomeTransactions,
        ports: PortDirectory,
        outbox: EventOutbox,
        releases: MessageAttachmentReleases,
        topics: MessageTopics,
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._outbox = outbox
        self._releases = releases
        self._topics = topics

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
        return MessagePageFacts(await self._linked(actor, facts), cursor)

    async def send(
        self, actor: Actor, conversation_id: UUID, incoming: IncomingMessage
    ) -> MessageFacts:
        """Append a message; a repeat of the same client id returns the message it made."""
        try:
            content = content_of(incoming.kind, incoming.body, len(incoming.attachments))
        except MessageBodyError as error:
            raise AppError("message_body_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
        duplicate = await self._duplicate(actor, conversation_id, incoming.client_id)
        if duplicate is not None:
            return duplicate
        kept = await self._hold(actor, incoming.attachments)
        unused: list[HeldObject] = []
        try:
            async with self._transactions.begin(
                TenancyScope(actor.home, actor.user_id, actor.org_id)
            ) as session:
                row = await find_conversation(session, actor.org_id, conversation_id, lock=True)
                existing = await session.scalar(
                    select(Message).where(
                        Message.conversation_id == conversation_id,
                        Message.sender_user_id == actor.user_id,
                        Message.client_id == incoming.client_id,
                    )
                )
                created = existing is None
                if existing is not None:
                    facts = await self._one(session, actor, existing)
                    unused = [
                        item for item in kept if not await _attachment_named(session, item.id)
                    ]
                else:
                    if await _blocked(session, conversation_id):
                        raise AppError("conversation_blocked", HTTPStatus.FORBIDDEN)
                    if incoming.reply_to is not None:
                        await _reply(session, conversation_id, incoming.reply_to)
                    _, facts = await self._append(
                        session,
                        actor,
                        NewMessage(row, content, incoming, kept),
                    )
        except Exception:
            await self._release(actor, kept)
            raise
        if unused:
            await self._release(actor, unused)
        elif kept:
            await self._prepare(actor, kept)
        result = (await self._linked(actor, (facts,)))[0]
        if created:
            await self._topics.message(conversation_id, result)
        return result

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
            facts = await self._one(session, actor, message)
        result = (await self._linked(actor, (facts,)))[0]
        await self._topics.updated(conversation_id, result)
        return result

    async def delete(
        self, actor: Actor, conversation_id: UUID, ids: list[UUID], *, single: bool = False
    ) -> None:
        """Hide the author's own messages; their files go back to files in G4.3."""
        wanted = list(dict.fromkeys(ids))
        if not wanted:
            raise AppError("message_not_found", HTTPStatus.NOT_FOUND)
        pinned: tuple[UUID, ...] | None = None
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
            if removed:
                await session.execute(
                    delete(MessageAttachment).where(MessageAttachment.message_id.in_(removed))
                )
            if removed:
                await session.execute(delete(MessagePin).where(MessagePin.message_id.in_(removed)))
                pinned = await _pinned_ids(session, conversation_id)
                row.pinned_message_id = pinned[0] if pinned else None
            if removed:
                await _refresh_last(session, row)
        await self._releases.owner(TenancyScope(actor.home, actor.user_id))
        if pinned is not None:
            await self._topics.pinned(conversation_id, pinned)
        if removed:
            await self._topics.deleted(conversation_id, removed)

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
            facts = await self._one(session, actor, message)
        result = (await self._linked(actor, (facts,)))[0]
        await self._topics.updated(conversation_id, result)
        return result

    async def pin(self, actor: Actor, conversation_id: UUID, message_id: UUID) -> tuple[UUID, ...]:
        """Pin the message at the end of the list, or unpin it when it is already pinned."""
        async with self._transactions.begin(
            TenancyScope(actor.home, actor.user_id, actor.org_id)
        ) as session:
            row = await find_conversation(session, actor.org_id, conversation_id, lock=True)
            await _message(session, conversation_id, message_id)
            existing = await session.get(MessagePin, (conversation_id, message_id))
            if existing is not None:
                await session.delete(existing)
                await session.flush()
            else:
                count = await session.scalar(
                    select(func.count())
                    .select_from(MessagePin)
                    .where(MessagePin.conversation_id == conversation_id)
                )
                if int(count or 0) >= MAX_PINS:
                    raise AppError("pin_limit", HTTPStatus.CONFLICT)
                last = await session.scalar(
                    select(func.coalesce(func.max(MessagePin.position), 0)).where(
                        MessagePin.conversation_id == conversation_id
                    )
                )
                session.add(
                    MessagePin(
                        conversation_id=conversation_id,
                        message_id=message_id,
                        store_org_id=row.store_org_id,
                        supplier_org_id=row.supplier_org_id,
                        pinned_by_user_id=actor.user_id,
                        position=int(last or 0) + 1,
                    )
                )
                await session.flush()
            pinned = await _pinned_ids(session, conversation_id)
            row.pinned_message_id = pinned[0] if pinned else None
        await self._topics.pinned(conversation_id, pinned)
        return pinned

    async def pinned(self, actor: Actor, conversation_id: UUID) -> tuple[MessageFacts, ...]:
        """The conversation's pinned messages, in the order they were pinned."""
        async with self._transactions.begin(
            TenancyScope(actor.home, actor.user_id, actor.org_id), read_only=True
        ) as session:
            await find_conversation(session, actor.org_id, conversation_id)
            peer = await peer_read(session, conversation_id, actor.org_id)
            rows = list(
                await session.scalars(
                    select(Message)
                    .join(MessagePin, MessagePin.message_id == Message.id)
                    .where(
                        MessagePin.conversation_id == conversation_id,
                        Message.deleted_at.is_(None),
                    )
                    .order_by(MessagePin.position, MessagePin.created_at, Message.id)
                )
            )
            facts = await message_facts(
                session,
                self._ports,
                rows,
                MessageScope(actor.org_id, actor.user_id, conversation_id, peer),
            )
        return await self._linked(actor, facts)

    async def download(
        self,
        actor: Actor,
        conversation_id: UUID,
        message_id: UUID,
        attachment_id: UUID,
    ) -> ObjectLink:
        """A 15-minute link to an attachment of a message the account may read."""
        async with self._transactions.begin(
            TenancyScope(actor.home, actor.user_id, actor.org_id), read_only=True
        ) as session:
            await find_conversation(session, actor.org_id, conversation_id)
            held_id = await session.scalar(
                select(MessageAttachment.held_object_id).where(
                    MessageAttachment.id == attachment_id,
                    MessageAttachment.message_id == message_id,
                    MessageAttachment.conversation_id == conversation_id,
                )
            )
        if held_id is None:
            raise AppError("message_attachment_not_found", HTTPStatus.NOT_FOUND)
        link = (
            await self._ports.get(HELD_OBJECTS).links(
                TenancyScope(actor.home, actor.user_id), [held_id]
            )
        ).get(held_id)
        if link is None:
            raise AppError("message_attachment_not_found", HTTPStatus.NOT_FOUND)
        return link

    async def _duplicate(
        self, actor: Actor, conversation_id: UUID, client_id: str
    ) -> MessageFacts | None:
        """The message this retry already made, if it exists."""
        async with self._transactions.begin(
            TenancyScope(actor.home, actor.user_id, actor.org_id), read_only=True
        ) as session:
            await find_conversation(session, actor.org_id, conversation_id)
            existing = await session.scalar(
                select(Message).where(
                    Message.conversation_id == conversation_id,
                    Message.sender_user_id == actor.user_id,
                    Message.client_id == client_id,
                )
            )
            if existing is None:
                return None
            facts = await self._one(session, actor, existing)
        return (await self._linked(actor, (facts,)))[0]

    async def _append(
        self, session: AsyncSession, actor: Actor, new: NewMessage
    ) -> tuple[Message, MessageFacts]:
        """The message with its next sequence, its files and its event."""
        at = datetime.now(UTC)
        row, content, incoming, kept = new.row, new.content, new.incoming, new.held
        highest = await session.scalar(
            select(func.max(Message.seq)).where(Message.conversation_id == row.id)
        )
        seq = max(row.last_seq, int(highest or 0)) + 1
        message = Message(
            id=new_id(),
            conversation_id=row.id,
            store_org_id=row.store_org_id,
            supplier_org_id=row.supplier_org_id,
            sender_org_id=actor.org_id,
            sender_user_id=actor.user_id,
            seq=seq,
            client_id=incoming.client_id,
            kind=content.kind.value,
            body=content.body,
            reply_to_id=incoming.reply_to,
            forwarded_from=incoming.forwarded_from,
            created_at=at,
        )
        session.add(message)
        row.last_seq = seq
        row.last_message_at = at
        row.last_message_kind = message.kind
        row.last_message_text = content.preview
        row.last_message_sender_org_id = actor.org_id
        row.updated_at = at
        await _mark_read(session, row, actor, message.seq)
        await session.flush()
        for position, item in enumerate(kept):
            session.add(
                MessageAttachment(
                    id=new_id(),
                    message_id=message.id,
                    conversation_id=row.id,
                    store_org_id=row.store_org_id,
                    supplier_org_id=row.supplier_org_id,
                    user_id=actor.user_id,
                    held_object_id=item.id,
                    position=position,
                    name=item.filename,
                    content_type=item.content_type,
                    size_bytes=item.size_bytes,
                    image=item.image,
                    created_at=at,
                )
            )
        await self._outbox.add(
            session,
            MessageSent(
                message_id=message.id,
                conversation_id=row.id,
                store_org_id=row.store_org_id,
                supplier_org_id=row.supplier_org_id,
                sender_org_id=actor.org_id,
                sender_user_id=actor.user_id,
                seq=message.seq,
                kind=message.kind,
                sent_at=at,
            ),
        )
        return message, await self._one(session, actor, message)

    async def _hold(self, actor: Actor, sources: tuple[AttachmentSource, ...]) -> list[HeldObject]:
        """Hold the sender's files on their objects, in their personal transaction."""
        if not sources:
            return []
        held = self._ports.get(HELD_OBJECTS)
        limit = (
            await held.limit(actor.home, actor.user_id)
            if any(isinstance(source, FromFile) for source in sources)
            else None
        )
        async with self._transactions.begin(TenancyScope(actor.home, actor.user_id)) as session:
            kept = []
            for source in sources:
                if isinstance(source, FromUpload):
                    kept.append(
                        await held.from_upload(
                            session,
                            source.upload_id,
                            UploadPurpose.MESSAGE_ATTACHMENT,
                        )
                    )
                else:
                    kept.append(
                        await held.from_file(
                            session,
                            Viewer(actor.user_id),
                            source.file_id,
                            (UploadPurpose.MESSAGE_ATTACHMENT, limit),
                        )
                    )
        return kept

    async def _release(self, actor: Actor, held: list[HeldObject]) -> None:
        """Give held objects back when a send or a duplicate did not use them."""
        if not held:
            return
        files = self._ports.get(HELD_OBJECTS)
        async with self._transactions.begin(TenancyScope(actor.home, actor.user_id)) as session:
            keys = await files.release(session, [item.id for item in held])
        await files.discard(actor.home, keys)

    async def _prepare(self, actor: Actor, held: list[HeldObject]) -> None:
        """Queue previews of the images among the new files."""
        if any(item.image for item in held):
            await self._ports.get(HELD_OBJECTS).prepare(actor.home, [item.id for item in held])

    async def _linked(
        self, actor: Actor, facts: tuple[MessageFacts, ...]
    ) -> tuple[MessageFacts, ...]:
        """Fill the signed links of the attachments, after the reading transaction."""
        held_ids = {item.held_id for fact in facts for item in fact.attachments}
        if not held_ids:
            return facts
        links = await self._ports.get(HELD_OBJECTS).links(
            TenancyScope(actor.home, actor.user_id), held_ids
        )
        return tuple(linked(fact, links) for fact in facts)

    async def _one(self, session: AsyncSession, actor: Actor, message: Message) -> MessageFacts:
        peer = await peer_read(session, message.conversation_id, actor.org_id)
        [facts] = await message_facts(
            session,
            self._ports,
            [message],
            MessageScope(actor.org_id, actor.user_id, message.conversation_id, peer),
        )
        return facts


async def _attachment_named(session: AsyncSession, held_id: UUID) -> bool:
    return (
        await session.scalar(
            select(MessageAttachment.id).where(MessageAttachment.held_object_id == held_id)
        )
        is not None
    )


async def _pinned_ids(session: AsyncSession, conversation_id: UUID) -> tuple[UUID, ...]:
    return tuple(
        await session.scalars(
            select(MessagePin.message_id)
            .where(MessagePin.conversation_id == conversation_id)
            .order_by(MessagePin.position, MessagePin.created_at, MessagePin.message_id)
        )
    )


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
