"""Deleting messages: for both sides, or only for the account that asks (ADR 0113).

An account's own message may go from both sides; the other side's message only from its own
view. One batch is one revision, whatever it mixes.
"""

from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.messaging.application import message_store as store
from gorbusha.features.messaging.application.attachment_releases import MessageAttachmentReleases
from gorbusha.features.messaging.application.conversation_facts import (
    find_conversation,
    parties_of,
)
from gorbusha.features.messaging.application.conversation_models import Actor
from gorbusha.features.messaging.application.message_removals import kept_by
from gorbusha.features.messaging.application.parts import MessagingParts
from gorbusha.features.messaging.infrastructure.records import (
    Conversation,
    Message,
    MessageAttachment,
    MessagePin,
)
from gorbusha.features.messaging.infrastructure.removal_records import MessageRemoval
from gorbusha.features.messaging.infrastructure.sealing import BodySeal


class MessageDeletion:
    """Removes messages from both sides or from one account's view."""

    def __init__(self, parts: MessagingParts, releases: MessageAttachmentReleases) -> None:
        self._transactions = parts.transactions
        self._topics = parts.topics
        self._seal = parts.seal
        self._releases = releases

    async def delete(
        self,
        actor: Actor,
        conversation_id: UUID,
        ids: list[UUID],
        *,
        for_everyone: bool,
        single: bool,
    ) -> None:
        """Remove the messages; with `for_everyone` the account's own go from both sides."""
        async with self._transactions.begin(TenancyScope(actor.user_id, actor.org_id)) as session:
            row = await find_conversation(session, actor.org_id, conversation_id, lock=True)
            found = await _visible(session, actor, conversation_id, ids)
            if not found:
                if single:
                    raise AppError("message_not_found", HTTPStatus.NOT_FOUND)
                return
            erased = [key for key, own in found.items() if own and for_everyone]
            removed = [key for key in found if key not in set(erased)]
            revision = store.touch(row)
            pinned = await _erase(session, row, erased, self._seal) if erased else None
            session.add_all(_removal(row, actor.org_id, key) for key in removed)
            parties = parties_of(row)
        if erased:
            # Вложения коллеги по аккаунту вернёт тик: его файлы открывает только его транзакция.
            await self._releases.owner(TenancyScope(actor.user_id))
        if pinned is not None:
            await self._topics.pinned(parties, conversation_id, pinned)
        await self._topics.deleted((actor.org_id,), conversation_id, [*erased, *removed], revision)
        if erased:
            other = parties.counterpart(actor.org_id)
            await self._topics.deleted((other,), conversation_id, erased, revision)


async def _visible(
    session: AsyncSession, actor: Actor, conversation_id: UUID, ids: list[UUID]
) -> dict[UUID, bool]:
    """The named messages the account still sees, and whether each is its own."""
    rows = await session.execute(
        select(Message.id, Message.sender_org_id)
        .where(
            Message.conversation_id == conversation_id,
            Message.id.in_(ids),
            Message.deleted_at.is_(None),
            kept_by(actor.org_id),
        )
        .order_by(Message.seq)
    )
    return {message_id: sender == actor.org_id for message_id, sender in rows}


async def _erase(
    session: AsyncSession, row: Conversation, ids: list[UUID], seal: BodySeal
) -> tuple[UUID, ...]:
    """Delete the messages for both sides; the pins that stay."""
    await session.execute(
        update(Message)
        .where(Message.id.in_(ids))
        .values(deleted_at=datetime.now(UTC), revision=row.revision)
    )
    await session.execute(delete(MessageAttachment).where(MessageAttachment.message_id.in_(ids)))
    await session.execute(delete(MessagePin).where(MessagePin.message_id.in_(ids)))
    pinned = await store.pinned_ids(session, row.id)
    row.pinned_message_id = pinned[0] if pinned else None
    await store.refresh_last(session, row, seal)
    return pinned


def _removal(row: Conversation, org_id: UUID, message_id: UUID) -> MessageRemoval:
    return MessageRemoval(
        message_id=message_id,
        org_id=org_id,
        conversation_id=row.id,
        store_org_id=row.store_org_id,
        supplier_org_id=row.supplier_org_id,
        revision=row.revision,
    )
