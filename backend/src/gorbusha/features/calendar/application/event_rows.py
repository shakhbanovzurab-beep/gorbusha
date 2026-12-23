"""The rows an event is written into: its calendar, its category, its reminders and series."""

from http import HTTPStatus
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.calendar.domain.events import EventDraft
from gorbusha.features.calendar.infrastructure.records import (
    Calendar,
    CalendarCategory,
    Event,
    EventReminder,
    Recurrence,
    ReminderDelivery,
)
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER


def fill(row: Event, draft: EventDraft) -> None:
    """The draft's own fields in the event's row."""
    row.title = draft.title.strip()
    row.description = draft.description
    row.starts_at = draft.starts_at
    row.ends_at = draft.ends_at
    row.all_day = draft.all_day
    row.display = draft.display
    row.group_id = draft.group_id
    row.color = draft.color
    row.category_id = draft.category_id
    row.priority = draft.priority
    row.linked_type = draft.linked_type
    row.linked_id = draft.linked_id


def add_parts(session: AsyncSession, row: Event, draft: EventDraft) -> None:
    """The reminders and the recurrence of a new or changed event."""
    for minutes in draft.reminders:
        session.add(
            EventReminder(event_id=row.id, minutes_before=minutes, account_id=row.account_id)
        )
    if draft.recurrence is not None:
        session.add(
            Recurrence(
                event_id=row.id, account_id=row.account_id,
                frequency=draft.recurrence.frequency,
                interval=draft.recurrence.interval,
                until=draft.recurrence.until, count=draft.recurrence.count,
            )
        )  # fmt: skip


async def drop_parts(session: AsyncSession, event_id: UUID) -> None:
    """Remove the event's reminders and recurrence, and the deliveries still waiting."""
    await session.execute(delete(EventReminder).where(EventReminder.event_id == event_id))
    await session.execute(delete(Recurrence).where(Recurrence.event_id == event_id))
    await session.execute(
        delete(ReminderDelivery).where(
            ReminderDelivery.event_id == event_id, ReminderDelivery.delivered_at.is_(None)
        )
    )


async def default_calendar(
    session: AsyncSession, ports: PortDirectory, account_id: UUID, user_id: UUID
) -> Calendar:
    """The account's default calendar, made on first use in the person's time zone."""
    calendar = await session.scalar(
        select(Calendar).where(Calendar.account_id == account_id, Calendar.is_default.is_(True))
    )
    if calendar is None:
        # Пояс человека, а не UTC: еженедельные 09:00 остаются 09:00 при переводе часов.
        profile = await ports.get(ACCOUNT_PROFILE_READER).profile(session, user_id)
        zone = "UTC" if profile is None or not profile.timezone else profile.timezone
        calendar = Calendar(id=new_id(), account_id=account_id, name="Календарь", timezone=zone)
        session.add(calendar)
        await session.flush()
    return calendar


async def account_category(
    session: AsyncSession, account_id: UUID, category_id: UUID | None
) -> CalendarCategory | None:
    """The named category of the account; another account's is not found."""
    if category_id is None:
        return None
    category = await session.get(CalendarCategory, category_id)
    if category is None or category.account_id != account_id:
        raise AppError("calendar_category_not_found", HTTPStatus.NOT_FOUND)
    return category
