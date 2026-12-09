"""Account calendars, events, categories, recurrences, reminders and links (G8.5).

A calendar belongs to one account; every member with the cabinet right reads and changes
its events. A series is stored once and expanded on read; a reminder becomes one delivery
row per occurrence, so a repeating event reminds on every turn and never twice.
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
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.db.model_base import ModelBase

DISPLAYS = "'auto', 'background'"
RESPONSES = "'accepted', 'declined', 'tentative', 'needs_action'"
PRIORITIES = "'none', 'low', 'medium', 'high'"
LINK_TYPES = "'room', 'meeting', 'task', 'order', 'supplier', 'store', 'user', 'note', 'event'"


def moment(*, default_now: bool = False, nullable: bool = False) -> Mapped[datetime]:
    return mapped_column(
        DateTime(timezone=True),
        server_default=func.now() if default_now else None,
        nullable=nullable,
    )


class Calendar(ModelBase):
    """One account's calendar; an account has a default one."""

    __tablename__ = "calendars"
    __table_args__ = (
        CheckConstraint("length(name) BETWEEN 1 AND 120", name="name_length"),
        Index("ix_calendars_account", "account_id"),
        Index(
            "uq_calendars_default",
            "account_id",
            unique=True,
            postgresql_where=text("is_default"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    account_id: Mapped[UUID] = mapped_column(Uuid)
    name: Mapped[str] = mapped_column(Text)
    timezone: Mapped[str] = mapped_column(Text, server_default="UTC")
    is_default: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    created_at: Mapped[datetime] = moment(default_now=True)


class CalendarCategory(ModelBase):
    """One account's event category with its own name and colour."""

    __tablename__ = "calendar_categories"
    __table_args__ = (
        CheckConstraint("length(name) BETWEEN 1 AND 120", name="name_length"),
        CheckConstraint("color ~ '^#[0-9A-Fa-f]{6}$'", name="color_form"),
        UniqueConstraint("account_id", "name", name="uq_calendar_categories_name"),
        Index("ix_calendar_categories_account", "account_id", "position"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    account_id: Mapped[UUID] = mapped_column(Uuid)
    name: Mapped[str] = mapped_column(Text)
    color: Mapped[str] = mapped_column(Text)
    position: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    created_at: Mapped[datetime] = moment(default_now=True)


class Event(ModelBase):
    """One event of an account calendar."""

    __tablename__ = "calendar_events"
    __table_args__ = (
        CheckConstraint("length(title) BETWEEN 1 AND 200", name="title_length"),
        CheckConstraint("length(description) <= 10000", name="description_length"),
        CheckConstraint("ends_at IS NULL OR ends_at >= starts_at", name="end_after_start"),
        CheckConstraint(f"display IN ({DISPLAYS})", name="display_known"),
        CheckConstraint("length(group_id) <= 120", name="group_length"),
        CheckConstraint("color IS NULL OR color ~ '^#[0-9A-Fa-f]{6}$'", name="color_form"),
        CheckConstraint(f"priority IN ({PRIORITIES})", name="priority_known"),
        CheckConstraint(
            f"linked_type IS NULL OR linked_type IN ({LINK_TYPES})", name="link_type_known"
        ),
        CheckConstraint(
            "(linked_type IS NULL AND linked_id IS NULL) OR "
            "(linked_type IS NOT NULL AND linked_id IS NOT NULL) OR "
            "(linked_type = 'room' AND linked_id IS NULL)",
            name="link_pair",
        ),
        Index("ix_calendar_events_account_time", "account_id", "starts_at"),
        Index("ix_calendar_events_calendar_time", "calendar_id", "starts_at"),
        Index(
            "ix_calendar_events_title_trgm",
            "title",
            postgresql_using="gin",
            postgresql_ops={"title": "gin_trgm_ops"},
        ),
        Index(
            "ix_calendar_events_description_trgm",
            "description",
            postgresql_using="gin",
            postgresql_ops={"description": "gin_trgm_ops"},
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    calendar_id: Mapped[UUID] = mapped_column(Uuid, ForeignKey("calendars.id", ondelete="CASCADE"))
    account_id: Mapped[UUID] = mapped_column(Uuid)
    created_by: Mapped[UUID] = mapped_column(Uuid)
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, server_default="")
    starts_at: Mapped[datetime] = moment()
    ends_at: Mapped[datetime | None] = moment(nullable=True)
    all_day: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    display: Mapped[str] = mapped_column(Text, server_default="auto")
    group_id: Mapped[str | None] = mapped_column(Text)
    color: Mapped[str | None] = mapped_column(Text)
    category_id: Mapped[UUID | None] = mapped_column(
        Uuid, ForeignKey("calendar_categories.id", ondelete="SET NULL")
    )
    priority: Mapped[str] = mapped_column(Text, server_default="none")
    linked_type: Mapped[str | None] = mapped_column(Text)
    linked_id: Mapped[UUID | None] = mapped_column(Uuid)
    created_at: Mapped[datetime] = moment(default_now=True)
    updated_at: Mapped[datetime] = moment(default_now=True)


class Recurrence(ModelBase):
    """How an event repeats; the current cabinet sends no series yet."""

    __tablename__ = "calendar_recurrences"
    __table_args__ = (
        CheckConstraint("frequency IN ('daily', 'weekly', 'monthly', 'yearly')", name="freq"),
        CheckConstraint("interval >= 1", name="interval_positive"),
    )

    event_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("calendar_events.id", ondelete="CASCADE"), primary_key=True
    )
    account_id: Mapped[UUID] = mapped_column(Uuid)
    frequency: Mapped[str] = mapped_column(Text)
    interval: Mapped[int] = mapped_column(Integer, server_default="1")
    until: Mapped[datetime | None] = moment(nullable=True)
    count: Mapped[int | None] = mapped_column(Integer)


class EventReminder(ModelBase):
    """One reminder before an event, in minutes; sent_at is null until it fires."""

    __tablename__ = "calendar_reminders"
    __table_args__ = (
        CheckConstraint("minutes_before BETWEEN 0 AND 10080", name="minutes_range"),
        Index("ix_calendar_reminders_event", "event_id"),
    )

    event_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("calendar_events.id", ondelete="CASCADE"), primary_key=True
    )
    minutes_before: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[UUID] = mapped_column(Uuid)
    created_at: Mapped[datetime] = moment(default_now=True)


class ReminderDelivery(ModelBase):
    """One occurrence's reminder, written when due and cleared by the cabinet.

    The unique key is what stops a repeated sweep from reminding twice; `delivered_at` is
    set by the client that showed it, so a delivery survives a reload until acknowledged.
    """

    __tablename__ = "calendar_reminder_deliveries"
    __table_args__ = (
        UniqueConstraint(
            "event_id",
            "occurrence_starts_at",
            "minutes_before",
            name="uq_calendar_reminder_deliveries_once",
        ),
        Index("ix_calendar_reminder_deliveries_pending", "account_id", "delivered_at", "due_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    account_id: Mapped[UUID] = mapped_column(Uuid)
    event_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("calendar_events.id", ondelete="CASCADE")
    )
    occurrence_starts_at: Mapped[datetime] = moment()
    minutes_before: Mapped[int] = mapped_column(Integer)
    due_at: Mapped[datetime] = moment()
    delivered_at: Mapped[datetime | None] = moment(nullable=True)
    created_at: Mapped[datetime] = moment(default_now=True)


class Attendee(ModelBase):
    """One invited person and their answer."""

    __tablename__ = "calendar_attendees"
    __table_args__ = (CheckConstraint(f"response IN ({RESPONSES})", name="response_known"),)

    event_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("calendar_events.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    account_id: Mapped[UUID] = mapped_column(Uuid)
    response: Mapped[str] = mapped_column(Text, server_default="needs_action")


class ExternalLink(ModelBase):
    """The provider's identity of an event synced from outside."""

    __tablename__ = "calendar_external_links"
    __table_args__ = (
        UniqueConstraint("provider", "external_id", name="uq_calendar_external_links_provider_id"),
    )

    event_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("calendar_events.id", ondelete="CASCADE"), primary_key=True
    )
    account_id: Mapped[UUID] = mapped_column(Uuid)
    provider: Mapped[str] = mapped_column(Text)
    external_id: Mapped[str] = mapped_column(Text)


CALENDAR_MODELS = (
    Calendar,
    CalendarCategory,
    Event,
    Recurrence,
    EventReminder,
    ReminderDelivery,
    Attendee,
    ExternalLink,
)
