"""Which video rooms still wait for their event (`meetings.pending_events`, B5).

Meetings closes a room that stood empty for an hour, and a closed room never opens again. A
scheduled meeting's room is made with the event, often days ahead, so the calendar names the
rooms whose event is still to come: the link sent to the guests keeps working until then.
"""

from collections.abc import Collection
from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.calendar.domain.recurrence import (
    Occurrence,
    RecurrenceLike,
    has_occurrence_from,
    zone_of,
)
from gorbusha.features.calendar.infrastructure.records import Calendar, Event, Recurrence

# Гости опаздывают, а у события без конца известно только начало: комната ждёт ещё час.
LATE: Final = timedelta(hours=1)
WHOLE_DAY: Final = timedelta(days=1)


def is_pending(event: Event, recurrence: RecurrenceLike | None, zone: str, now: datetime) -> bool:
    """Whether the event, or a later turn of its series, has not ended at `now`."""
    ends_at = event.ends_at
    if event.all_day:
        ends_at = max(ends_at or event.starts_at, event.starts_at + WHOLE_DAY)
    since = now - LATE
    if (ends_at or event.starts_at) >= since:
        return True
    if recurrence is None:
        return False
    return has_occurrence_from(
        Occurrence(event.starts_at, ends_at), recurrence, zone_of(zone), since
    )


class PendingRoomEvents:
    """The rooms the sweep must keep for their events; read as the sweep role."""

    async def pending(
        self, session: AsyncSession, room_ids: Collection[UUID], now: datetime
    ) -> frozenset[UUID]:
        """The rooms among `room_ids` whose event has not ended at `now`."""
        if not room_ids:
            return frozenset()
        rows = await session.execute(
            select(Event, Recurrence, Calendar.timezone)
            .join(Calendar, Calendar.id == Event.calendar_id)
            .outerjoin(Recurrence, Recurrence.event_id == Event.id)
            .where(Event.linked_type == "room", Event.linked_id.in_(room_ids))
        )
        return frozenset(
            event.linked_id
            for event, recurrence, zone in rows
            if event.linked_id is not None and is_pending(event, recurrence, zone, now)
        )
