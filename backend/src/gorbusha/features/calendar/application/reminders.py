"""Calendar reminders: due occurrences become one delivery per person (G8.5 upgrade).

A sweep looks at every event with a reminder in the database, expands a series near the present and
writes a delivery row for each reminder whose moment has come. The unique key makes a repeated
sweep harmless; the cabinet reads the pending deliveries and acknowledges what it showed, so a
reload neither loses a reminder nor shows it twice.
"""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Final
from uuid import UUID

from sqlalchemy import or_, select, tuple_, update
from sqlalchemy.dialects.postgresql import insert

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.calendar.domain.recurrence import Occurrence, Window, occurrences, zone_of
from gorbusha.features.calendar.infrastructure.records import (
    Calendar,
    Event,
    EventReminder,
    Recurrence,
    ReminderDelivery,
)

# How late a reminder may still be written after a missed sweep.
GRACE: Final = timedelta(minutes=10)
PAGE: Final = 1_000
MAX_AHEAD: Final = timedelta(minutes=10_080)
STALE: Final = timedelta(days=1)


@dataclass(frozen=True, slots=True)
class ReminderFacts:
    id: UUID
    event_id: UUID
    title: str
    starts_at: datetime
    minutes_before: int
    due_at: datetime


class CalendarReminders:
    """Writes due deliveries and serves the ones the cabinet has not shown."""

    def __init__(
        self, transactions: Transactions, clock: Callable[[], datetime] | None = None
    ) -> None:
        self._transactions = transactions
        self._clock = clock or (lambda: datetime.now(UTC))

    async def sweep(self) -> int:
        """One pass over; how many deliveries it wrote."""
        now = self._clock()
        written = 0
        after: tuple[UUID, int] | None = None
        while True:
            rows = await self._page(now, after)
            if not rows:
                return written
            written += await self._write(rows, now)
            if len(rows) < PAGE:
                return written
            last = rows[-1][0]
            after = (last.event_id, last.minutes_before)

    async def _page(
        self, now: datetime, after: tuple[UUID, int] | None
    ) -> list[tuple[EventReminder, Event, Recurrence | None, str | None]]:
        query = (
            select(EventReminder, Event, Recurrence, Calendar.timezone)
            .join(Event, Event.id == EventReminder.event_id)
            .join(Calendar, Calendar.id == Event.calendar_id)
            .outerjoin(Recurrence, Recurrence.event_id == EventReminder.event_id)
            # Прошедшее событие напомнить уже не может: без нижней границы минутный обход
            # перечитывал бы все напоминания за всю историю.
            .where(
                or_(
                    Recurrence.event_id.is_not(None),
                    Event.starts_at.between(now - GRACE, now + MAX_AHEAD),
                )
            )
        )
        if after is not None:
            # Граница страницы может пройти между двумя напоминаниями одного события.
            query = query.where(
                tuple_(EventReminder.event_id, EventReminder.minutes_before) > after
            )
        async with self._transactions.begin(TenancyScope(), read_only=True, sweep=True) as session:
            return list(
                await session.execute(
                    query.order_by(EventReminder.event_id, EventReminder.minutes_before).limit(PAGE)
                )
            )

    async def _write(
        self,
        rows: list[tuple[EventReminder, Event, Recurrence | None, str | None]],
        now: datetime,
    ) -> int:
        grouped: dict[UUID, tuple[Event, list[int], Recurrence | None, str | None]] = {}
        for reminder, event, recurrence, timezone in rows:
            entry = grouped.setdefault(event.id, (event, [], recurrence, timezone))
            entry[1].append(reminder.minutes_before)
        pending: dict[UUID, list[dict[str, object]]] = defaultdict(list)
        for event, minutes, recurrence, timezone in grouped.values():
            for starts_at, ahead in _due(event, tuple(minutes), recurrence, timezone, now):
                pending[event.account_id].append(
                    {
                        "id": new_id(),
                        "account_id": event.account_id,
                        "event_id": event.id,
                        "occurrence_starts_at": starts_at,
                        "minutes_before": ahead,
                        "due_at": starts_at - timedelta(minutes=ahead),
                    }
                )
        written = 0
        for account_id, values in pending.items():
            async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
                written += len(
                    (
                        await session.scalars(
                            insert(ReminderDelivery)
                            .values(values)
                            .on_conflict_do_nothing(
                                index_elements=[
                                    ReminderDelivery.event_id,
                                    ReminderDelivery.occurrence_starts_at,
                                    ReminderDelivery.minutes_before,
                                ]
                            )
                            .returning(ReminderDelivery.id)
                        )
                    ).all()
                )
        return written

    async def pending(self, account_id: UUID) -> tuple[ReminderFacts, ...]:
        """What is due and not yet acknowledged, earliest first."""
        now = self._clock()
        async with self._transactions.begin(
            TenancyScope(org_id=account_id), read_only=True
        ) as session:
            rows = list(
                await session.execute(
                    select(ReminderDelivery, Event.title)
                    .join(Event, Event.id == ReminderDelivery.event_id)
                    .where(
                        ReminderDelivery.account_id == account_id,
                        ReminderDelivery.delivered_at.is_(None),
                        ReminderDelivery.due_at <= now,
                        ReminderDelivery.due_at >= now - STALE,
                    )
                    .order_by(ReminderDelivery.due_at, ReminderDelivery.id)
                    .limit(PAGE)
                )
            )
        return tuple(
            ReminderFacts(
                delivery.id,
                delivery.event_id,
                title,
                delivery.occurrence_starts_at,
                delivery.minutes_before,
                delivery.due_at,
            )
            for delivery, title in rows
        )

    async def acknowledge(self, account_id: UUID, delivery_id: UUID) -> None:
        """Mark a shown reminder as delivered; a foreign or unknown one is 404."""
        now = self._clock()
        async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
            found = await session.scalar(
                update(ReminderDelivery)
                .where(
                    ReminderDelivery.id == delivery_id,
                    ReminderDelivery.account_id == account_id,
                )
                .values(delivered_at=now)
                .returning(ReminderDelivery.id)
            )
        if found is None:
            raise AppError("calendar_reminder_not_found", HTTPStatus.NOT_FOUND)


def _due(
    event: Event,
    minutes: tuple[int, ...],
    recurrence: Recurrence | None,
    timezone: str | None,
    now: datetime,
) -> list[tuple[datetime, int]]:
    """The (occurrence start, minutes) pairs whose moment has come within the grace."""
    found: list[tuple[datetime, int]] = []
    starts: tuple[datetime, ...] = (event.starts_at,)
    if recurrence is not None:
        zone = zone_of(timezone)
        starts = tuple(
            item.starts_at
            for item in occurrences(
                Occurrence(event.starts_at, event.ends_at),
                recurrence,
                zone,
                Window(
                    now - GRACE + timedelta(minutes=min(minutes)),
                    now + timedelta(minutes=max(minutes)) + GRACE,
                ),
            )
        )
    for starts_at in starts:
        for ahead in minutes:
            due_at = starts_at - timedelta(minutes=ahead)
            if now - GRACE <= due_at <= now:
                found.append((starts_at, ahead))
    return found
