"""The mail client's own rows: labels, drafts with their files (ADR 0100)."""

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
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase

COLORS = "'gray', 'red', 'orange', 'yellow', 'green', 'teal', 'blue', 'violet', 'pink'"


class Label(ModelBase):
    """A label of the account's mail: the platform's own, never written to IMAP."""

    __tablename__ = "mail_labels"
    __table_args__ = (
        CheckConstraint("length(name) BETWEEN 1 AND 60", name="name"),
        CheckConstraint(f"color IN ({COLORS})", name="color_known"),
        Index("uq_mail_labels_org_name", "org_id", text("lower(name)"), unique=True),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(Text)
    color: Mapped[str] = mapped_column(Text, server_default="gray")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class MessageLabel(ModelBase):
    """A label put on a message."""

    __tablename__ = "mail_message_labels"
    __table_args__ = (Index("ix_mail_message_labels_label", "label_id"),)

    message_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("mail_messages.id", ondelete="CASCADE"), primary_key=True
    )
    label_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("mail_labels.id", ondelete="CASCADE"), primary_key=True
    )
    org_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"))


class Draft(ModelBase):
    """A message being written: autosaved, sent once, then removed."""

    __tablename__ = "mail_drafts"
    __table_args__ = (
        CheckConstraint("mode IN ('new', 'reply', 'reply_all', 'forward')", name="mode"),
        CheckConstraint("length(subject) <= 1000", name="subject"),
        CheckConstraint("length(html) <= 2000000", name="html"),
        CheckConstraint("length(text) <= 1000000", name="text"),
        Index("ix_mail_drafts_org_updated", "org_id", "updated_at"),
        Index(
            "ix_mail_drafts_source_message",
            "source_message_id",
            postgresql_where=text("source_message_id IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"))
    user_id: Mapped[UUID] = mapped_column(Uuid)
    mode: Mapped[str] = mapped_column(Text, server_default="new")
    # Письмо, на которое отвечают или которое пересылают.
    source_message_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("mail_messages.id", ondelete="SET NULL")
    )
    to_addresses: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    cc_addresses: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    bcc_addresses: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    subject: Mapped[str] = mapped_column(Text, server_default="")
    html: Mapped[str] = mapped_column(Text, server_default="")
    text: Mapped[str] = mapped_column(Text, server_default="")
    # Растёт с каждым сохранением: устаревшее автосохранение не затирает новое.
    version: Mapped[int] = mapped_column(Integer, server_default="1")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DraftAttachment(ModelBase):
    """A file of a draft, kept under the mail prefix of the bucket until the draft is sent."""

    __tablename__ = "mail_draft_attachments"
    __table_args__ = (
        CheckConstraint("length(filename) BETWEEN 1 AND 255", name="filename"),
        CheckConstraint("size_bytes > 0", name="size_positive"),
        Index("ix_mail_draft_attachments_draft", "draft_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    org_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("organizations.id", ondelete="CASCADE"))
    draft_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("mail_drafts.id", ondelete="CASCADE"))
    filename: Mapped[str] = mapped_column(Text)
    content_type: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(Integer)
    object_key: Mapped[str] = mapped_column(Text)
    # Картинка внутри текста письма: уходит как inline-часть с Content-ID, равным id.
    inline: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
