"""One row per call between the two accounts of a conversation (ADR 0112).

The server, not the two browsers, decides how a call ended. `deadline_at` is the one timer:
while a call rings it is the end of the ringing; while it is active, the moment both sides
have been silent for too long; after its end, the moment to retry the thread's service
message, and NULL once that message exists.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Index, Text, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase
from gorbusha.features.messaging.infrastructure.records import MESSAGING_MODELS, moment
from gorbusha.features.messaging.infrastructure.removal_records import MessageRemoval


class ConversationCall(ModelBase):
    """A one-to-one call: its two sides, its state and its outcome."""

    __tablename__ = "conversation_calls"
    __table_args__ = (
        CheckConstraint("media IN ('audio', 'video')", name="media_known"),
        CheckConstraint("state IN ('ringing', 'active', 'ended')", name="state_known"),
        CheckConstraint(
            "outcome IS NULL OR outcome IN ('ended', 'missed', 'declined')", name="outcome_known"
        ),
        CheckConstraint("(state = 'ended') = (outcome IS NOT NULL)", name="outcome_matches"),
        CheckConstraint("(state = 'ended') = (ended_at IS NOT NULL)", name="end_matches"),
        CheckConstraint("length(answerer_device) <= 64", name="device_length"),
        Index("ix_conversation_calls_conversation", "conversation_id"),
        Index("ix_conversation_calls_caller", "caller_user_id"),
        Index("ix_conversation_calls_answerer", "answerer_user_id"),
        Index(
            "ix_conversation_calls_due",
            "deadline_at",
            postgresql_where=text("deadline_at IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    conversation_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("conversations.id", ondelete="CASCADE")
    )
    store_org_id: Mapped[UUID] = mapped_column(Uuid)
    supplier_org_id: Mapped[UUID] = mapped_column(Uuid)
    caller_org_id: Mapped[UUID] = mapped_column(Uuid)
    caller_user_id: Mapped[UUID] = mapped_column(Uuid)
    answerer_user_id: Mapped[UUID | None] = mapped_column(Uuid)
    # Вкладка, ответившая первой: остальные устройства аккаунта перестают звонить.
    answerer_device: Mapped[str | None] = mapped_column(Text)
    media: Mapped[str] = mapped_column(Text)
    state: Mapped[str] = mapped_column(Text, server_default="ringing")
    outcome: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = moment(default_now=True)
    answered_at: Mapped[datetime | None] = moment(nullable=True)
    ended_at: Mapped[datetime | None] = moment(nullable=True)
    deadline_at: Mapped[datetime | None] = moment(nullable=True)


MESSENGER_MODELS = (*MESSAGING_MODELS, ConversationCall, MessageRemoval)
