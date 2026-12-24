"""A clarifying question Leo waits on inside one run (agent §5.3, §8.2)."""

from datetime import datetime
from typing import Final
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    Uuid,
    func,
)
from sqlalchemy import text as sql_text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase

CLARIFICATION_STATUSES: Final = "'proposed', 'answered', 'expired', 'superseded'"
TAINT_SOURCES: Final = sql_text("'{}'::text[]")


class AgentClarificationRecord(ModelBase):
    """A question Leo asked the person: its options, answer and the run waiting for it."""

    __tablename__ = "agent_clarifications"
    __table_args__ = (
        CheckConstraint(f"status IN ({CLARIFICATION_STATUSES})", name="status_known"),
        CheckConstraint("jsonb_array_length(options) BETWEEN 2 AND 5", name="options_count"),
        CheckConstraint("taint BETWEEN 0 AND 2", name="taint_level"),
        CheckConstraint(
            "(status = 'answered') = (answer IS NOT NULL AND answered_at IS NOT NULL)",
            name="answered_has_text",
        ),
        Index("ix_agent_clarifications_run", "run_id"),
        Index("ix_agent_clarifications_thread", "thread_id"),
        Index(
            "ix_agent_clarifications_proposed",
            "user_id",
            "created_at",
            postgresql_where=sql_text("status = 'proposed'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[UUID] = mapped_column(Uuid)
    thread_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("agent_threads.id", ondelete="CASCADE")
    )
    run_id: Mapped[UUID] = mapped_column(Uuid)
    call_id: Mapped[str] = mapped_column(Text)
    question: Mapped[str] = mapped_column(Text)
    options: Mapped[list[str]] = mapped_column(JSONB)
    allow_free_text: Mapped[bool] = mapped_column(Boolean, server_default="true")
    allow_multiple: Mapped[bool] = mapped_column(Boolean, server_default="false")
    status: Mapped[str] = mapped_column(Text, server_default="proposed")
    answer: Mapped[str | None] = mapped_column(Text)
    taint: Mapped[int] = mapped_column(Integer, server_default="0")
    taint_sources: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=TAINT_SOURCES)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


CLARIFICATION_MODELS: Final = (AgentClarificationRecord,)
