"""Calendar events as the screens read them: one row, or every occurrence of a series."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.calendar.application.links import LinkFacts
from gorbusha.features.calendar.domain.events import EventDraft, RecurrenceDraft
from gorbusha.features.calendar.domain.recurrence import Occurrence, Window, occurrences, zone_of
from gorbusha.features.calendar.infrastructure.records import (
    Calendar,
    CalendarCategory,
    Event,
    EventReminder,
    Recurrence,
)


@dataclass(frozen=True, slots=True)
class RecurrenceFacts:
    """How a stored event repeats."""

    frequency: str
    interval: int
    until: datetime | None
    count: int | None


@dataclass(frozen=True, slots=True)
class EventFacts:
    """One event, or one occurrence of a repeating event."""

    id: UUID
    title: str
    description: str
    starts_at: datetime
    ends_at: datetime | None
    all_day: bool
    display: str
    group_id: str | None
    color: str | None
    category_id: UUID | None
    category_name: str | None
    category_color: str | None
    priority: str
    reminders: tuple[int, ...]
    recurrence: RecurrenceFacts | None
    linked_type: str | None
    linked_id: UUID | None
    link: LinkFacts | None
    occurrence_id: str
    series_id: UUID | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class EventParts:
    """What an event has beside its own row."""

    category: CalendarCategory | None = None
    reminders: Sequence[int] = ()
    recurrence: RecurrenceFacts | None = None
    link: LinkFacts | None = None


def event_facts(row: Event, parts: EventParts, occurrence: Occurrence | None = None) -> EventFacts:
    """The event itself, or the given occurrence of its series."""
    shown = occurrence or Occurrence(row.starts_at, row.ends_at)
    category = parts.category
    return EventFacts(
        id=row.id,
        title=row.title,
        description=row.description,
        starts_at=shown.starts_at,
        ends_at=shown.ends_at,
        all_day=row.all_day,
        display=row.display,
        group_id=row.group_id,
        color=row.color,
        category_id=row.category_id,
        category_name=None if category is None else category.name,
        category_color=None if category is None else category.color,
        priority=row.priority,
        reminders=tuple(sorted(set(parts.reminders))),
        recurrence=parts.recurrence,
        linked_type=row.linked_type,
        linked_id=row.linked_id,
        link=parts.link,
        occurrence_id=(
            str(row.id) if occurrence is None else f"{row.id}:{shown.starts_at.isoformat()}"
        ),
        series_id=None if occurrence is None else row.id,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def draft_of(facts: EventFacts) -> EventDraft:
    """The stored event as the draft that would write it again unchanged."""
    repeat = facts.recurrence
    return EventDraft(
        title=facts.title, starts_at=facts.starts_at, ends_at=facts.ends_at,
        all_day=facts.all_day, description=facts.description, display=facts.display,
        group_id=facts.group_id, color=facts.color, category_id=facts.category_id,
        priority=facts.priority, reminders=facts.reminders,
        recurrence=(
            None
            if repeat is None
            else RecurrenceDraft(repeat.frequency, repeat.interval, repeat.until, repeat.count)
        ),
        linked_type=facts.linked_type, linked_id=facts.linked_id,
    )  # fmt: skip


def recurrence_facts(stored: Recurrence | RecurrenceDraft) -> RecurrenceFacts:
    """The recurrence of a row or of the draft that has just been written."""
    return RecurrenceFacts(stored.frequency, stored.interval, stored.until, stored.count)


async def event_parts(session: AsyncSession, row: Event) -> EventParts:
    """The category, reminders and recurrence of one event."""
    reminders = await session.scalars(
        select(EventReminder.minutes_before).where(EventReminder.event_id == row.id)
    )
    stored = await session.get(Recurrence, row.id)
    category = (
        None if row.category_id is None else await session.get(CalendarCategory, row.category_id)
    )
    return EventParts(
        category, tuple(reminders), None if stored is None else recurrence_facts(stored)
    )


@dataclass(frozen=True, slots=True)
class _Refs:
    """Everything one list needs beside the event rows."""

    calendars: Mapping[UUID, str | None]
    recurrences: Mapping[UUID, RecurrenceFacts]
    reminders: Mapping[UUID, list[int]]
    categories: Mapping[UUID, CalendarCategory]


async def _load_refs(session: AsyncSession, account_id: UUID, rows: list[Event]) -> _Refs:
    ids = [row.id for row in rows]
    calendars = {
        calendar_row[0]: calendar_row[1]
        for calendar_row in await session.execute(
            select(Calendar.id, Calendar.timezone).where(
                Calendar.id.in_({item.calendar_id for item in rows})
            )
        )
    }
    recurrences = {
        recurrence_row.event_id: recurrence_facts(recurrence_row)
        for recurrence_row in await session.scalars(
            select(Recurrence).where(Recurrence.event_id.in_(ids))
        )
    }
    reminders: dict[UUID, list[int]] = {}
    for reminder_row in await session.scalars(
        select(EventReminder).where(EventReminder.event_id.in_(ids))
    ):
        reminders.setdefault(reminder_row.event_id, []).append(reminder_row.minutes_before)
    categories = {
        category_row.id: category_row
        for category_row in await session.scalars(
            select(CalendarCategory).where(
                CalendarCategory.account_id == account_id,
                CalendarCategory.id.in_(
                    {row.category_id for row in rows if row.category_id is not None}
                ),
            )
        )
    }
    return _Refs(calendars, recurrences, reminders, categories)


async def occurrences_of(
    session: AsyncSession, account_id: UUID, rows: list[Event], window: Window
) -> tuple[EventFacts, ...]:
    """Every occurrence of these events inside the window, earliest first."""
    if not rows:
        return ()
    refs = await _load_refs(session, account_id, rows)
    found: list[EventFacts] = []
    for row in rows:
        original = Occurrence(row.starts_at, row.ends_at)
        parts = EventParts(
            category=None if row.category_id is None else refs.categories.get(row.category_id),
            reminders=refs.reminders.get(row.id, []),
            recurrence=refs.recurrences.get(row.id),
        )
        if parts.recurrence is not None:
            zone = zone_of(refs.calendars.get(row.calendar_id))
            found.extend(
                event_facts(row, parts, occurrence)
                for occurrence in occurrences(original, parts.recurrence, zone, window)
            )
        elif row.starts_at < window.end and (row.ends_at is None or row.ends_at >= window.start):
            found.append(event_facts(row, parts))
    return tuple(sorted(found, key=lambda item: (item.starts_at, item.id)))
