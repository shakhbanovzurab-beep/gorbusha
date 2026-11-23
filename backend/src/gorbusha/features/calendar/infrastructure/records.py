"""Account calendars, events, recurrences, attendees and external links (G8.5).

A calendar belongs to one account; every member with the cabinet right reads and changes
its events. The recurrence and external-link tables are present for the contract, while the
cabinet's current screens create single and grouped events.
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


class Event(ModelBase):
    """One event of an account calendar."""

    __tablename__ = "calendar_events"
    __table_args__ = (
        CheckConstraint("length(title) BETWEEN 1 AND 200", name="title_length"),
        CheckConstraint("length(description) <= 10000", name="description_length"),
        CheckConstraint("ends_at IS NULL OR ends_at >= starts_at", name="end_after_start"),
        CheckConstraint(f"display IN ({DISPLAYS})", name="display_known"),
        CheckConstraint("length(group_id) <= 120", name="group_length"),
        Index("ix_calendar_events_account_time", "account_id", "starts_at"),
        Index("ix_calendar_events_calendar_time", "calendar_id", "starts_at"),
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


class Attendee(ModelBase):
    """One invited person and their answer."""

    __tablename__ = "calendar_attendees"
    __table_args__ = (
        CheckConstraint(f"response IN ({RESPONSES})", name="response_known"),
        UniqueConstraint("event_id", "user_id", name="uq_calendar_attendees_event_user"),
    )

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
        UniqueConstraint("provider", "external_id", name="uq_calendar_external_provider_id"),
    )

    event_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("calendar_events.id", ondelete="CASCADE"), primary_key=True
    )
    account_id: Mapped[UUID] = mapped_column(Uuid)
    provider: Mapped[str] = mapped_column(Text)
    external_id: Mapped[str] = mapped_column(Text)


CALENDAR_MODELS = (Calendar, Event, Recurrence, Attendee, ExternalLink)
