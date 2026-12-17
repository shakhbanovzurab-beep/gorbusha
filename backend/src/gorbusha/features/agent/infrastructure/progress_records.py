"""A run's durable progress row (Leo §5.3, §11.1).

One row exists for a run that is running: admission inserts it with the terms, each segment
claims it with a conditional update of `segment`, and the winner alone may rewrite its
checkpoint. A card pause and every end delete it — the database's conversation rows stay
authoritative; the row is only the in-flight continuation state.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, Uuid, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase


class AgentRunProgressRecord(ModelBase):
    """The in-flight progress of one run that may be continued by another worker segment."""

    __tablename__ = "agent_run_progress"
    __table_args__ = (
        CheckConstraint("segment >= 0", name="segment_not_negative"),
        Index("ix_agent_run_progress_user", "user_id"),
    )

    run_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(Uuid)
    thread_id: Mapped[UUID] = mapped_column(Uuid)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Номер сегмента, которым сейчас владеет воркер: условное обновление выбирает одного.
    segment: Mapped[int] = mapped_column(Integer, server_default="0")
    # Условия принятого хода (TurnPayload): по ним поднимается продолжение.
    terms: Mapped[dict[str, Any]] = mapped_column(JSONB)
    checkpoint: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default="'{}'::jsonb")
    # Решение по карточке, продолжение эпилога которого ещё идёт; None для обычного хода.
    resumed_action_id: Mapped[UUID | None] = mapped_column(Uuid)
    # Ответ на уточняющий вопрос, с которого продолжается ход; None для остальных.
    resumed_clarification_id: Mapped[UUID | None] = mapped_column(Uuid)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
