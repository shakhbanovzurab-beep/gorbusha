"""Tickets, their thread, files and canned replies (G7.1).

A ticket belongs to one account and one person opened it. Every message carries the same
account so row-level security admits the account's people; the operator session adds the
`app_operator()` policy on top. Internal notes are messages the user's read path never
returns. Canned replies are operator content and live in the EU platform home.
"""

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
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase, table_info
from gorbusha.core.kernel.homes import Home

STATUSES = "'open', 'awaiting_you', 'resolved'"
CATEGORIES = "'billing', 'bug', 'account', 'feature', 'other'"
AUTHORS = "'you', 'support', 'system'"
KINDS = "'reply', 'note'"
EVENTS = "'acknowledged', 'resolved', 'reopened', 'assigned'"
PRIORITIES = "'low', 'normal', 'high', 'urgent'"


def moment(*, default_now: bool = False, nullable: bool = False) -> Mapped[datetime]:
    return mapped_column(
        DateTime(timezone=True),
        server_default=func.now() if default_now else None,
        nullable=nullable,
    )


class Ticket(ModelBase):
    """One support ticket of one account."""

    __tablename__ = "support_tickets"
    __table_args__ = (
        CheckConstraint(f"status IN ({STATUSES})", name="status_known"),
        CheckConstraint(f"category IN ({CATEGORIES})", name="category_known"),
        CheckConstraint(f"priority IN ({PRIORITIES})", name="priority_known"),
        CheckConstraint("rating IS NULL OR rating IN ('good', 'bad')", name="rating_known"),
        CheckConstraint("length(subject) BETWEEN 1 AND 120", name="subject_length"),
        CheckConstraint("length(account_name) BETWEEN 1 AND 120", name="account_name_length"),
        CheckConstraint("length(account_email) <= 254", name="account_email_length"),
        CheckConstraint("length(last_message) <= 200", name="last_message_length"),
        UniqueConstraint("number", name="uq_support_tickets_number"),
        Index("ix_support_tickets_account", "account_id", "updated_at"),
        Index("ix_support_tickets_status", "status", "updated_at"),
        Index("ix_support_tickets_assignee", "assignee_id", "updated_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    account_id: Mapped[UUID] = mapped_column(Uuid)
    account_name: Mapped[str] = mapped_column(Text)
    account_email: Mapped[str] = mapped_column(Text)
    account_plan: Mapped[str] = mapped_column(Text, server_default="free")
    channel: Mapped[str] = mapped_column(Text, server_default="web")
    opened_by: Mapped[UUID] = mapped_column(Uuid)
    number: Mapped[int] = mapped_column(Integer)
    subject: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="open")
    unread: Mapped[bool] = mapped_column(Boolean, server_default=false())
    operator_unread: Mapped[int] = mapped_column(Integer, server_default="0")
    rating: Mapped[str | None] = mapped_column(Text)
    priority: Mapped[str] = mapped_column(Text, server_default="normal")
    assignee_id: Mapped[str | None] = mapped_column(Text)
    operator_read_at: Mapped[datetime | None] = moment(nullable=True)
    last_message: Mapped[str] = mapped_column(Text, server_default="")
    last_author: Mapped[str] = mapped_column(Text, server_default="you")
    last_message_at: Mapped[datetime] = moment(default_now=True)
    created_at: Mapped[datetime] = moment(default_now=True)
    updated_at: Mapped[datetime] = moment(default_now=True)


class Message(ModelBase):
    """One message or internal note of a ticket."""

    __tablename__ = "support_messages"
    __table_args__ = (
        CheckConstraint(f"author IN ({AUTHORS})", name="author_known"),
        CheckConstraint(f"kind IN ({KINDS})", name="kind_known"),
        CheckConstraint(f"event IS NULL OR event IN ({EVENTS})", name="event_known"),
        CheckConstraint("length(body) <= 5000", name="body_length"),
        CheckConstraint("length(author_name) <= 120", name="author_name_length"),
        Index("ix_support_messages_ticket", "ticket_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    ticket_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("support_tickets.id", ondelete="CASCADE")
    )
    account_id: Mapped[UUID] = mapped_column(Uuid)
    author: Mapped[str] = mapped_column(Text)
    author_user_id: Mapped[UUID | None] = mapped_column(Uuid)
    author_name: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text, server_default="reply")
    event: Mapped[str | None] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text, server_default="")
    created_at: Mapped[datetime] = moment(default_now=True)


class Attachment(ModelBase):
    """One file of a ticket message, stored in the home's bucket."""

    __tablename__ = "support_attachments"
    __table_args__ = (
        CheckConstraint("size_bytes BETWEEN 1 AND 10485760", name="size_range"),
        CheckConstraint("length(name) BETWEEN 1 AND 255", name="name_length"),
        CheckConstraint("length(content_type) BETWEEN 1 AND 255", name="content_type_length"),
        CheckConstraint("length(object_key) BETWEEN 1 AND 1024", name="key_length"),
        Index("ix_support_attachments_message", "message_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    message_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("support_messages.id", ondelete="CASCADE")
    )
    ticket_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("support_tickets.id", ondelete="CASCADE")
    )
    account_id: Mapped[UUID] = mapped_column(Uuid)
    name: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(Integer)
    content_type: Mapped[str] = mapped_column(Text)
    object_key: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = moment(default_now=True)


class CannedReply(ModelBase):
    """A saved operator answer, with `{name}` replaced on insert."""

    __tablename__ = "support_canned_replies"
    __table_args__ = (
        CheckConstraint("length(title) BETWEEN 1 AND 120", name="title_length"),
        CheckConstraint("length(body) BETWEEN 1 AND 5000", name="body_length"),
        {"info": table_info(homes=(Home.EU,), seeded_by_migration=True)},
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = moment(default_now=True)


SUPPORT_MODELS = (Ticket, Message, Attachment, CannedReply)
