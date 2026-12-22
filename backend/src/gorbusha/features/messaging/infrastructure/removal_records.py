"""Messages one account removed only from its own view (ADR 0113).

The message stays for the other side, so its row is untouched: a removal is the account's
own mark over it. `revision` is the conversation's revision of the removal, so the account's
other devices learn about it from the same change feed as everything else.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import ForeignKey, Index, Integer, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase
from gorbusha.features.messaging.infrastructure.records import moment


class MessageRemoval(ModelBase):
    """One message hidden from one account."""

    __tablename__ = "message_removals"
    __table_args__ = (Index("ix_message_removals_feed", "conversation_id", "org_id", "revision"),)

    message_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("messages.id", ondelete="CASCADE"), primary_key=True
    )
    org_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    conversation_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("conversations.id", ondelete="CASCADE")
    )
    store_org_id: Mapped[UUID] = mapped_column(Uuid)
    supplier_org_id: Mapped[UUID] = mapped_column(Uuid)
    revision: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = moment(default_now=True)
