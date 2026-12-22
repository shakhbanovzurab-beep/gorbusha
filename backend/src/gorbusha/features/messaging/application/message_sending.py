"""The send path: one message appended under the conversation's lock (G4.2, ADR 0099)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.files.contracts.held_objects import HeldObject
from gorbusha.features.messaging.application import message_store as store
from gorbusha.features.messaging.application.conversation_facts import (
    find_conversation,
    parties_of,
)
from gorbusha.features.messaging.application.conversation_models import Actor, Parties
from gorbusha.features.messaging.application.facts import MessageFacts
from gorbusha.features.messaging.application.message_files import AttachmentSource, MessageFiles
from gorbusha.features.messaging.application.parts import MessagingParts
from gorbusha.features.messaging.contracts.events import MessageSent
from gorbusha.features.messaging.domain.messages import MessageContent, MessageKind
from gorbusha.features.messaging.infrastructure.records import (
    Conversation,
    Message,
    MessageAttachment,
)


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
class Sent:
    """What a send's transaction made: the message, its sides and the files it did not use."""

    facts: MessageFacts
    parties: Parties
    created: bool
    unused: list[HeldObject]


class MessageSending:
    """Finds a retried send and stores a new one with its files and its event."""

    def __init__(self, parts: MessagingParts, files: MessageFiles) -> None:
        self._transactions = parts.transactions
        self._ports = parts.ports
        self._outbox = parts.outbox
        self._files = files
        self._seal = parts.seal

    async def duplicate(
        self, actor: Actor, conversation_id: UUID, client_id: str
    ) -> MessageFacts | None:
        """The message this retry already made, if it exists."""
        async with self._transactions.begin(
            TenancyScope(actor.user_id, actor.org_id), read_only=True
        ) as session:
            await find_conversation(session, actor.org_id, conversation_id)
            existing = await session.scalar(_by_client(conversation_id, actor, client_id))
            if existing is None:
                return None
            facts = await store.fact_of(session, self._ports, self._seal, actor, existing)
        return (await self._files.linked(actor, (facts,)))[0]

    async def store(
        self,
        actor: Actor,
        conversation_id: UUID,
        parts: tuple[MessageContent, IncomingMessage, list[HeldObject]],
    ) -> Sent:
        """The send's transaction: the next sequence under the conversation's lock."""
        _, incoming, kept = parts
        async with self._transactions.begin(TenancyScope(actor.user_id, actor.org_id)) as session:
            row = await find_conversation(session, actor.org_id, conversation_id, lock=True)
            existing = await session.scalar(_by_client(conversation_id, actor, incoming.client_id))
            if existing is not None:
                facts = await store.fact_of(session, self._ports, self._seal, actor, existing)
                unused = [
                    item for item in kept if not await store.attachment_named(session, item.id)
                ]
                return Sent(facts, parties_of(row), created=False, unused=unused)
            if await store.blocked(session, conversation_id):
                raise AppError("conversation_blocked", HTTPStatus.FORBIDDEN)
            if incoming.reply_to is not None:
                await store.check_reply(session, actor, conversation_id, incoming.reply_to)
            message = await self._append(session, actor, row, parts)
            facts = await store.fact_of(session, self._ports, self._seal, actor, message)
            return Sent(facts, parties_of(row), created=True, unused=[])

    async def _append(
        self,
        session: AsyncSession,
        actor: Actor,
        row: Conversation,
        parts: tuple[MessageContent, IncomingMessage, list[HeldObject]],
    ) -> Message:
        """The message with its next sequence, its files and its event."""
        content, incoming, kept = parts
        at = datetime.now(UTC)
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
            reply_to_id=incoming.reply_to,
            forwarded_from=incoming.forwarded_from,
            created_at=at,
        )
        store.touch(row, message)
        store.write_body(message, content.body, self._seal)
        session.add(message)
        row.last_seq, row.last_message_at, row.updated_at = seq, at, at
        row.last_message_kind = message.kind
        row.last_message_sender_org_id = actor.org_id
        store.write_preview(row, content.preview, self._seal)
        await store.mark_read(session, row, actor, message.seq)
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
        return message


def _by_client(conversation_id: UUID, actor: Actor, client_id: str) -> Select[Message]:
    """The sender's message with this client id: a retried send finds the first one."""
    return select(Message).where(
        Message.conversation_id == conversation_id,
        Message.sender_user_id == actor.user_id,
        Message.client_id == client_id,
    )
