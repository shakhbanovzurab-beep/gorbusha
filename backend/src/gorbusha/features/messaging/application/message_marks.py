"""Reactions and pinned messages of a conversation (G4.2)."""

from http import HTTPStatus
from uuid import UUID

from sqlalchemy import func, select

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.messaging.application.conversation_facts import (
    find_conversation,
    parties_of,
)
from gorbusha.features.messaging.application.conversation_models import Actor
from gorbusha.features.messaging.application.facts import (
    MessageFacts,
    message_facts,
    message_scope,
)
from gorbusha.features.messaging.application.message_files import MessageFiles
from gorbusha.features.messaging.application.message_removals import kept_by, readers_of
from gorbusha.features.messaging.application.message_store import (
    fact_of,
    live_message,
    pinned_ids,
    touch,
)
from gorbusha.features.messaging.application.parts import MessagingParts
from gorbusha.features.messaging.infrastructure.records import (
    Message,
    MessagePin,
    MessageReaction,
)

MAX_PINS = 50


class MessageMarks:
    """Puts reactions on messages and pins messages above the conversation."""

    def __init__(self, parts: MessagingParts, files: MessageFiles) -> None:
        self._transactions = parts.transactions
        self._ports = parts.ports
        self._topics = parts.topics
        self._files = files
        self._seal = parts.seal

    async def react(
        self, actor: Actor, conversation_id: UUID, message_id: UUID, emoji: str
    ) -> MessageFacts:
        """Put the person's emoji on a message, or take the same one back."""
        chosen = emoji.strip()
        if not 1 <= len(chosen) <= 32:
            raise AppError("reaction_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        async with self._transactions.begin(TenancyScope(actor.user_id, actor.org_id)) as session:
            row = await find_conversation(session, actor.org_id, conversation_id, lock=True)
            message = await live_message(session, actor, conversation_id, message_id)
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
            touch(row, message)
            await session.flush()
            facts = await fact_of(session, self._ports, self._seal, actor, message)
            readers = await readers_of(session, row, message_id)
        result = (await self._files.linked(actor, (facts,)))[0]
        await self._topics.updated(readers, conversation_id, result)
        return result

    async def pin(self, actor: Actor, conversation_id: UUID, message_id: UUID) -> tuple[UUID, ...]:
        """Pin the message at the end of the list, or unpin it when it is already pinned."""
        async with self._transactions.begin(TenancyScope(actor.user_id, actor.org_id)) as session:
            row = await find_conversation(session, actor.org_id, conversation_id, lock=True)
            await live_message(session, actor, conversation_id, message_id)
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
            pinned = await pinned_ids(session, conversation_id)
            row.pinned_message_id = pinned[0] if pinned else None
            parties = parties_of(row)
        await self._topics.pinned(parties, conversation_id, pinned)
        return pinned

    async def pinned(self, actor: Actor, conversation_id: UUID) -> tuple[MessageFacts, ...]:
        """The conversation's pinned messages, in the order they were pinned."""
        async with self._transactions.begin(
            TenancyScope(actor.user_id, actor.org_id), read_only=True
        ) as session:
            await find_conversation(session, actor.org_id, conversation_id)
            scope = await message_scope(session, conversation_id, actor.org_id, actor.user_id)
            rows = list(
                await session.scalars(
                    select(Message)
                    .join(MessagePin, MessagePin.message_id == Message.id)
                    .where(
                        MessagePin.conversation_id == conversation_id,
                        Message.deleted_at.is_(None),
                        kept_by(actor.org_id),
                    )
                    .order_by(MessagePin.position, MessagePin.created_at, Message.id)
                )
            )
            facts = await message_facts(session, self._ports, rows, scope, self._seal)
        return await self._files.linked(actor, facts)
