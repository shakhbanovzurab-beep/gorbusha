"""The calendar facts other slices may subscribe to (G8.5)."""

from datetime import datetime
from typing import ClassVar
from uuid import UUID

from gorbusha.core.events.domain_event import DomainEvent


class EventCreated(DomainEvent):
    event_type: ClassVar[str] = "calendar.event.created"
    version: ClassVar[int] = 1

    event_id: UUID
    account_id: UUID
    starts_at: datetime


class EventChanged(DomainEvent):
    event_type: ClassVar[str] = "calendar.event.changed"
    version: ClassVar[int] = 1

    event_id: UUID
    account_id: UUID
    starts_at: datetime


class EventCancelled(DomainEvent):
    event_type: ClassVar[str] = "calendar.event.cancelled"
    version: ClassVar[int] = 1

    event_id: UUID
    account_id: UUID
    starts_at: datetime


CALENDAR_EVENTS: tuple[type[DomainEvent], ...] = (EventCreated, EventChanged, EventCancelled)
