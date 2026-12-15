"""Leo's readings of messages, the person's feedback per sender and their writing style."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, Text, Uuid, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase


class Reading(ModelBase):
    """What Leo understood of one message, and what the person did with it."""

    __tablename__ = "mail_readings"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'ready', 'failed', 'skipped')", name="status"),
        CheckConstraint("triage IS NULL OR triage IN ('needs_you', 'fyi', 'low')", name="triage"),
        CheckConstraint(
            "user_triage IS NULL OR user_triage IN ('needs_you', 'fyi', 'low')",
            name="user_triage",
        ),
        CheckConstraint("urgency IS NULL OR urgency IN ('high', 'medium', 'low')", name="urgency"),
        CheckConstraint("source IS NULL OR source IN ('model', 'rules')", name="source"),
        Index("ix_mail_readings_org_triage", "org_id", "triage"),
        Index(
            "ix_mail_readings_pending",
            "org_id",
            "created_at",
            postgresql_where=text("status = 'pending'"),
        ),
    )

    message_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("mail_messages.id", ondelete="CASCADE"), primary_key=True
    )
    org_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(Text, server_default="pending")
    # model — прочитала модель Leo; rules — только признаки письма, без модели.
    source: Mapped[str | None] = mapped_column(Text)
    triage: Mapped[str | None] = mapped_column(Text)
    urgency: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text, server_default="")
    action: Mapped[str] = mapped_column(Text, server_default="")
    consequence: Mapped[str] = mapped_column(Text, server_default="")
    summary: Mapped[str] = mapped_column(Text, server_default="")
    reply_by: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Ключевые пункты, задачи, факты (даты, суммы, условия), открытые вопросы, обещания.
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    error: Mapped[str | None] = mapped_column(Text)
    # Решение человека поверх решения Leo и его работа с письмом в «Ждут вас».
    user_triage: Mapped[str | None] = mapped_column(Text)
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    snoozed_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SenderFeedback(ModelBase):
    """How often the person disagreed or agreed with Leo about one sender's mail."""

    __tablename__ = "mail_sender_feedback"

    org_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    address: Mapped[str] = mapped_column(Text, primary_key=True)
    dismissed: Mapped[int] = mapped_column(Integer, server_default="0")
    confirmed: Mapped[int] = mapped_column(Integer, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class StyleProfile(ModelBase):
    """How the account writes, learnt from its sent mail."""

    __tablename__ = "mail_style_profiles"

    org_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    profile: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    samples: Mapped[int] = mapped_column(Integer, server_default="0")
    # Сколько отправленных писем было, когда профиль построен: новый строится через 10 новых.
    sent_total: Mapped[int] = mapped_column(Integer, server_default="0")
    built_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
