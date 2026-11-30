"""Complaints, their evidence and their processing history (moderation plan)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase

TARGETS = "'supplier', 'store'"
REASONS = "'fraud', 'rules', 'false_info', 'service', 'suspicious', 'other'"
STATUSES = "'new', 'reviewing', 'confirmed', 'rejected', 'closed'"
EVENTS = "'status', 'comment', 'request_info', 'warning', 'restrict', 'block', 'unblock'"


def moment(*, default_now: bool = False, nullable: bool = False) -> Mapped[datetime]:
    return mapped_column(
        DateTime(timezone=True),
        server_default=func.now() if default_now else None,
        nullable=nullable,
    )


class Complaint(ModelBase):
    """One complaint one person filed about one supplier or store."""

    __tablename__ = "complaints"
    __table_args__ = (
        CheckConstraint(f"target_type IN ({TARGETS})", name="target_known"),
        CheckConstraint(f"reason IN ({REASONS})", name="reason_known"),
        CheckConstraint(f"status IN ({STATUSES})", name="status_known"),
        CheckConstraint("length(target_name) BETWEEN 1 AND 200", name="target_name_length"),
        CheckConstraint("length(reason) <= 32", name="reason_length"),
        CheckConstraint("length(description) BETWEEN 1 AND 5000", name="description_length"),
        CheckConstraint("length(resolution) <= 5000", name="resolution_length"),
        UniqueConstraint("number", name="uq_complaints_number"),
        Index("ix_complaints_account", "account_id", "created_at"),
        Index("ix_complaints_status", "status", "created_at"),
        Index("ix_complaints_target", "target_id", "created_at"),
        Index("ix_complaints_submitter", "submitted_by", "created_at"),
        Index(
            "uq_complaints_open",
            "submitted_by",
            "target_type",
            "target_id",
            "reason",
            unique=True,
            postgresql_where=text("status NOT IN ('rejected', 'closed')"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    number: Mapped[int] = mapped_column(Integer)
    account_id: Mapped[UUID] = mapped_column(Uuid)
    submitted_by: Mapped[UUID] = mapped_column(Uuid)
    reporter_name: Mapped[str] = mapped_column(Text, server_default="")
    reporter_email: Mapped[str] = mapped_column(Text, server_default="")
    target_type: Mapped[str] = mapped_column(Text)
    target_id: Mapped[UUID] = mapped_column(Uuid)
    target_name: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="new")
    resolution: Mapped[str] = mapped_column(Text, server_default="")
    created_at: Mapped[datetime] = moment(default_now=True)
    updated_at: Mapped[datetime] = moment(default_now=True)


class ComplaintAttachment(ModelBase):
    """One file attached to a complaint, kept in the home's bucket."""

    __tablename__ = "complaint_attachments"
    __table_args__ = (
        CheckConstraint("size_bytes BETWEEN 1 AND 10485760", name="size_range"),
        CheckConstraint("length(name) BETWEEN 1 AND 255", name="name_length"),
        CheckConstraint("length(content_type) BETWEEN 1 AND 255", name="content_type_length"),
        CheckConstraint("length(object_key) BETWEEN 1 AND 1024", name="key_length"),
        Index("ix_complaint_attachments_complaint", "complaint_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    complaint_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("complaints.id", ondelete="CASCADE")
    )
    account_id: Mapped[UUID] = mapped_column(Uuid)
    name: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(Integer)
    content_type: Mapped[str] = mapped_column(Text)
    object_key: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = moment(default_now=True)


class ComplaintEvent(ModelBase):
    """One step of the complaint's history: a status move, a note, a request or a sanction."""

    __tablename__ = "complaint_events"
    __table_args__ = (
        CheckConstraint(f"kind IN ({EVENTS})", name="kind_known"),
        CheckConstraint("length(body) <= 5000", name="body_length"),
        Index("ix_complaint_events_complaint", "complaint_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    complaint_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("complaints.id", ondelete="CASCADE")
    )
    account_id: Mapped[UUID] = mapped_column(Uuid)
    actor_user_id: Mapped[UUID | None] = mapped_column(Uuid)
    actor_name: Mapped[str] = mapped_column(Text, server_default="Администратор")
    kind: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text, server_default="")
    internal: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    created_at: Mapped[datetime] = moment(default_now=True)


COMPLAINT_MODELS = (Complaint, ComplaintAttachment, ComplaintEvent)
