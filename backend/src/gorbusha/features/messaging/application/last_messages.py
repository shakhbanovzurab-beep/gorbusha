"""The last message of a conversation as one account sees it (G4.2, ADR 0113).

The conversation row keeps the last message both sides have. An account that removed
messages from its own view has its own last message, read from the history.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import select, true
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from gorbusha.features.messaging.application.message_removals import kept_by
from gorbusha.features.messaging.application.message_store import preview_of
from gorbusha.features.messaging.infrastructure.records import Conversation, Message
from gorbusha.features.messaging.infrastructure.removal_records import MessageRemoval
from gorbusha.features.messaging.infrastructure.sealing import BodySeal


@dataclass(frozen=True, slots=True)
class LastMessageFacts:
    seq: int
    kind: str
    text: str
    at: datetime
    from_me: bool


async def last_kept(
    session: AsyncSession, conversation_ids: Collection[UUID], org_id: UUID
) -> dict[UUID, Message | None]:
    """The newest message the account sees, only for conversations it removed something from.

    The others are absent: their stored last message is right for both sides.
    """
    if not conversation_ids:
        return {}
    newest = aliased(
        Message,
        select(Message)
        .where(
            Message.conversation_id == Conversation.id,
            Message.deleted_at.is_(None),
            kept_by(org_id),
        )
        .order_by(Message.seq.desc())
        .limit(1)
        .lateral(),
    )
    rows = await session.execute(
        select(Conversation.id, newest)
        .outerjoin(newest, true())
        .where(
            Conversation.id.in_(
                select(MessageRemoval.conversation_id).where(
                    MessageRemoval.conversation_id.in_(conversation_ids),
                    MessageRemoval.org_id == org_id,
                )
            )
        )
    )
    return {conversation_id: message for conversation_id, message in rows}


def last_seen(
    row: Conversation, kept: dict[UUID, Message | None], org_id: UUID, seal: BodySeal
) -> LastMessageFacts | None:
    """The list's last line; an account that removed messages has its own."""
    if row.id not in kept:
        return _shared_last(row, org_id, seal)
    message = kept[row.id]
    if message is None:
        return None
    return LastMessageFacts(
        seq=message.seq,
        kind=message.kind,
        text=preview_of(message, seal),
        at=message.created_at,
        from_me=message.sender_org_id == org_id,
    )


def _shared_last(row: Conversation, org_id: UUID, seal: BodySeal) -> LastMessageFacts | None:
    if row.last_message_at is None or row.last_message_kind is None:
        return None
    return LastMessageFacts(
        seq=row.last_seq,
        kind=row.last_message_kind,
        text=seal.open_text(row.last_message_text, row.last_message_sealed),
        at=row.last_message_at,
        from_me=row.last_message_sender_org_id == org_id,
    )
