"""The order of the conversation list and the cursor that walks it (G4.2, ADR 0112).

Pinned conversations come first on the first page, not first within each page, so a pinned
chat with an old message is never lost behind a hundred newer ones.
"""

import base64
import binascii
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import Select, and_, func, or_, select

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.messaging.infrastructure.records import Conversation, ConversationPin


@dataclass(frozen=True, slots=True)
class ListPosition:
    """The last conversation of a page."""

    pinned: bool
    at: datetime
    conversation_id: UUID


def ordered(
    statement: Select[Conversation], org_id: UUID, after: ListPosition | None
) -> Select[Conversation]:
    """Pinned first, then the newest message; from `after` on when a page is continued."""
    pinned = (
        select(ConversationPin.conversation_id)
        .where(
            ConversationPin.conversation_id == Conversation.id,
            ConversationPin.org_id == org_id,
            ConversationPin.pinned.is_(True),
        )
        .exists()
    )
    at = func.coalesce(Conversation.last_message_at, Conversation.created_at)
    if after is not None:
        later = or_(at < after.at, and_(at == after.at, Conversation.id < after.conversation_id))
        statement = statement.where(or_(~pinned, later) if after.pinned else and_(~pinned, later))
    return statement.order_by(pinned.desc(), at.desc(), Conversation.id.desc())


def cursor_of(row: Conversation, *, pinned: bool) -> str:
    """The opaque cursor after this conversation."""
    at = row.last_message_at or row.created_at
    raw = f"{int(pinned)}|{at.isoformat()}|{row.id}"
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def position_of(cursor: str | None) -> ListPosition | None:
    """The position a cursor names; a malformed one is refused with 422."""
    if not cursor:
        return None
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        pinned, at, conversation_id = raw.split("|", 2)
        return ListPosition(pinned == "1", datetime.fromisoformat(at), UUID(conversation_id))
    except (ValueError, UnicodeDecodeError, binascii.Error) as error:
        raise AppError("conversation_cursor_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
