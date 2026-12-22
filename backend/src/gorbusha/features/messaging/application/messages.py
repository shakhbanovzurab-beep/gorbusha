"""Sending, reading and acting on messages (G4.2).

`Messages` is the slice's one entry for a conversation's history and every action on a
message; files go through `MessageFiles`, reactions and pins through `MessageMarks`, and
every body is stored through the seal (ADR 0099).
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import delete, select, update

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.files.contracts.held_objects import ObjectLink
from gorbusha.features.messaging.application import message_store as store
from gorbusha.features.messaging.application.attachment_releases import MessageAttachmentReleases
from gorbusha.features.messaging.application.conversation_facts import (
    find_conversation,
    parties_of,
)
from gorbusha.features.messaging.application.conversation_models import Actor
from gorbusha.features.messaging.application.facts import (
    MessageFacts,
    MessagePageFacts,
    message_facts,
    message_scope,
)
from gorbusha.features.messaging.application.message_files import MessageFiles
from gorbusha.features.messaging.application.message_marks import MessageMarks
from gorbusha.features.messaging.application.message_sending import IncomingMessage, MessageSending
from gorbusha.features.messaging.application.parts import MessagingParts
from gorbusha.features.messaging.domain.messages import (
    MessageBodyError,
    content_of,
    editable,
)
from gorbusha.features.messaging.infrastructure.records import (
    Message,
    MessageAttachment,
    MessagePin,
)

# IncomingMessage — часть поверхности модуля: его импортируют инструменты Лео.
__all__ = ("IncomingMessage", "MessagePage", "Messages")

MAX_LIMIT = 100
DEFAULT_LIMIT = 50


@dataclass(frozen=True, slots=True)
class MessagePage:
    """The history request's bounds."""

    after_seq: int | None = None
    before_seq: int | None = None
    limit: int = DEFAULT_LIMIT


class Messages:
    """The conversation's history and every action on a message."""

    def __init__(self, parts: MessagingParts, releases: MessageAttachmentReleases) -> None:
        self._transactions = parts.transactions
        self._ports = parts.ports
        self._releases = releases
        self._topics = parts.topics
        self._seal = parts.seal
        self._files = MessageFiles(parts.transactions, parts.ports)
        self._marks = MessageMarks(parts, self._files)
        self._sending = MessageSending(parts, self._files)

    async def history(
        self, actor: Actor, conversation_id: UUID, page: MessagePage
    ) -> MessagePageFacts:
        """Up to `limit` messages around `after_seq` or `before_seq`, oldest first."""
        limit = max(1, min(page.limit, MAX_LIMIT))
        async with self._transactions.begin(
            TenancyScope(actor.user_id, actor.org_id), read_only=True
        ) as session:
            # Ревизия — до сообщений: изменённое между запросами придёт ещё раз, а не потеряется.
            revision = (await find_conversation(session, actor.org_id, conversation_id)).revision
            scope = await message_scope(session, conversation_id, actor.org_id, actor.user_id)
            statement = select(Message).where(
                Message.conversation_id == conversation_id, Message.deleted_at.is_(None)
            )
            if page.after_seq is not None:
                statement = statement.where(Message.seq > page.after_seq)
                rows, cursor = await store.newer(session, statement, limit)
            else:
                if page.before_seq is not None:
                    statement = statement.where(Message.seq < page.before_seq)
                rows, cursor = await store.older(session, statement, limit)
            facts = await message_facts(session, self._ports, rows, scope, self._seal)
        return MessagePageFacts(await self._files.linked(actor, facts), cursor, revision)

    async def send(
        self, actor: Actor, conversation_id: UUID, incoming: IncomingMessage
    ) -> MessageFacts:
        """Append a message; a repeat of the same client id returns the message it made."""
        try:
            content = content_of(incoming.kind, incoming.body, len(incoming.attachments))
        except MessageBodyError as error:
            raise AppError("message_body_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
        duplicate = await self._sending.duplicate(actor, conversation_id, incoming.client_id)
        if duplicate is not None:
            return duplicate
        kept = await self._files.hold(actor, incoming.attachments)
        try:
            sent = await self._sending.store(actor, conversation_id, (content, incoming, kept))
        except Exception:
            await self._files.release(actor, kept)
            raise
        if sent.unused:
            await self._files.release(actor, sent.unused)
        elif kept:
            await self._files.prepare(kept)
        result = (await self._files.linked(actor, (sent.facts,)))[0]
        if sent.created:
            await self._topics.message(sent.parties, conversation_id, result)
        return result

    async def edit(
        self, actor: Actor, conversation_id: UUID, message_id: UUID, text: str
    ) -> MessageFacts:
        """Change the text of the author's own message within the hour."""
        async with self._transactions.begin(TenancyScope(actor.user_id, actor.org_id)) as session:
            row = await find_conversation(session, actor.org_id, conversation_id, lock=True)
            message = await store.live_message(session, conversation_id, message_id)
            if message.sender_user_id != actor.user_id:
                raise AppError("message_not_found", HTTPStatus.NOT_FOUND)
            at = datetime.now(UTC)
            if not editable(message.kind, message.created_at, message.deleted_at, at):
                raise AppError("message_not_editable", HTTPStatus.CONFLICT)
            if not text.strip() or len(text) > 10_000:
                raise AppError("message_body_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
            store.write_body(message, {"text": text}, self._seal)
            message.edited_at = at
            store.touch(row, message)
            if message.seq == row.last_seq:
                store.write_preview(row, text, self._seal)
            facts = await store.fact_of(session, self._ports, self._seal, actor, message)
            parties = parties_of(row)
        result = (await self._files.linked(actor, (facts,)))[0]
        await self._topics.updated(parties, conversation_id, result)
        return result

    async def delete(
        self, actor: Actor, conversation_id: UUID, ids: list[UUID], *, single: bool = False
    ) -> None:
        """Hide the author's own messages; their files go back to files in G4.3."""
        wanted = list(dict.fromkeys(ids))
        if not wanted:
            raise AppError("message_not_found", HTTPStatus.NOT_FOUND)
        pinned: tuple[UUID, ...] | None = None
        revision = 0
        async with self._transactions.begin(TenancyScope(actor.user_id, actor.org_id)) as session:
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
                    .values(deleted_at=datetime.now(UTC), revision=row.revision + 1)
                    .returning(Message.id)
                )
            )
            if single and not removed:
                raise AppError("message_not_found", HTTPStatus.NOT_FOUND)
            if removed:
                revision = store.touch(row)
                await session.execute(
                    delete(MessageAttachment).where(MessageAttachment.message_id.in_(removed))
                )
                await session.execute(delete(MessagePin).where(MessagePin.message_id.in_(removed)))
                pinned = await store.pinned_ids(session, conversation_id)
                row.pinned_message_id = pinned[0] if pinned else None
                await store.refresh_last(session, row, self._seal)
            parties = parties_of(row)
        await self._releases.owner(TenancyScope(actor.user_id))
        if pinned is not None:
            await self._topics.pinned(parties, conversation_id, pinned)
        if removed:
            await self._topics.deleted(parties, conversation_id, removed, revision)

    async def react(
        self, actor: Actor, conversation_id: UUID, message_id: UUID, emoji: str
    ) -> MessageFacts:
        """Put the person's emoji on a message, or take the same one back."""
        return await self._marks.react(actor, conversation_id, message_id, emoji)

    async def pin(self, actor: Actor, conversation_id: UUID, message_id: UUID) -> tuple[UUID, ...]:
        """Pin the message at the end of the list, or unpin it when it is already pinned."""
        return await self._marks.pin(actor, conversation_id, message_id)

    async def pinned(self, actor: Actor, conversation_id: UUID) -> tuple[MessageFacts, ...]:
        """The conversation's pinned messages, in the order they were pinned."""
        return await self._marks.pinned(actor, conversation_id)

    async def download(
        self, actor: Actor, conversation_id: UUID, message_id: UUID, attachment_id: UUID
    ) -> ObjectLink:
        """A 15-minute link to an attachment of a message the account may read."""
        return await self._files.download(actor, conversation_id, message_id, attachment_id)
