"""What an account no longer sees because it removed it only for itself (ADR 0113).

Every read of messages for an account goes through `kept_by`; a live frame about one message
goes to `readers_of`, so a message a side removed never comes back to it by an edit or a
reaction of the other side.
"""

from uuid import UUID

from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from gorbusha.features.messaging.infrastructure.records import Conversation, Message
from gorbusha.features.messaging.infrastructure.removal_records import MessageRemoval


def kept_by(
    org_id: UUID, message_id: InstrumentedAttribute[UUID] = Message.id
) -> ColumnElement[bool]:
    """The account has not removed the message from its own view."""
    return (
        ~select(MessageRemoval.message_id)
        .where(MessageRemoval.message_id == message_id, MessageRemoval.org_id == org_id)
        .exists()
    )


async def readers_of(
    session: AsyncSession, conversation: Conversation, message_id: UUID
) -> tuple[UUID, ...]:
    """The accounts of the conversation that still see this message."""
    gone = set(
        await session.scalars(
            select(MessageRemoval.org_id).where(MessageRemoval.message_id == message_id)
        )
    )
    sides = (conversation.store_org_id, conversation.supplier_org_id)
    return tuple(org_id for org_id in sides if org_id not in gone)
