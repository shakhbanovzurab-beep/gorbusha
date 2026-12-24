"""A scheduled meeting's room waits for the meeting, and a moved one gets a live link."""

import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import update

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.calendar.application.pending_rooms import PendingRoomEvents
from gorbusha.features.calendar.domain.events import EventDraft, RecurrenceDraft
from gorbusha.features.meetings.application.event_rooms import EventRooms
from gorbusha.features.meetings.contracts import ROOM_LINKS
from gorbusha.features.meetings.infrastructure.room_records import RoomRecord
from tests.features.calendar.bench import calendar_events
from tests.features.orders.test_send import seed
from tests.harness.database_access import DatabaseAccess

NOW = datetime(2026, 12, 24, 9, 0, tzinfo=UTC)
HOUR = timedelta(hours=1)
DAY = timedelta(days=1)
ROOMS = ROOM_LINKS.bind(EventRooms("https://example.test"))


THREE_WEEKS_AGO = NOW - 21 * DAY


def meeting(
    starts_at: datetime, ends_at: datetime | None = None, series: RecurrenceDraft | None = None
) -> EventDraft:
    """An event that asks for a video room."""
    return EventDraft("Созвон", starts_at, ends_at, recurrence=series, linked_type="room")


def weekly_since(series: RecurrenceDraft) -> EventDraft:
    """A series of one-hour meetings that began three weeks ago."""
    return meeting(THREE_WEEKS_AGO, THREE_WEEKS_AGO + HOUR, series)


async def waits(db: DatabaseAccess, workers: DatabaseAccess, draft: EventDraft) -> bool:
    """Whether the sweep is told to keep the event's room at `NOW`."""
    store, user, _ = await seed(db)
    made = await calendar_events(db, ROOMS).create(store, user, draft)
    assert made.linked_id is not None
    async with workers.transactions.begin(TenancyScope(), read_only=True, sweep=True) as session:
        asked = [made.linked_id, uuid.uuid4()]
        pending = await PendingRoomEvents().pending(session, asked, NOW)
    assert pending <= {made.linked_id}
    return bool(pending)


@pytest.mark.parametrize(
    "draft",
    [
        meeting(NOW + 30 * DAY, NOW + 30 * DAY + HOUR),
        meeting(NOW - HOUR, NOW + HOUR),
        meeting(NOW - HOUR / 2),
        replace(meeting(NOW - 9 * HOUR), all_day=True),
        weekly_since(RecurrenceDraft("weekly")),
        weekly_since(RecurrenceDraft("weekly", count=9)),
        weekly_since(RecurrenceDraft("daily", until=NOW + DAY)),
    ],
)
async def test_a_room_waits_for_its_event(
    db: DatabaseAccess, workers: DatabaseAccess, draft: EventDraft
) -> None:
    assert await waits(db, workers, draft)


@pytest.mark.parametrize(
    "draft",
    [
        meeting(NOW - 3 * HOUR, NOW - 2 * HOUR),
        meeting(NOW - 3 * HOUR),
        weekly_since(RecurrenceDraft("weekly", count=2)),
        weekly_since(RecurrenceDraft("daily", until=NOW - 5 * DAY)),
    ],
)
async def test_a_room_is_let_go_an_hour_after_its_event(
    db: DatabaseAccess, workers: DatabaseAccess, draft: EventDraft
) -> None:
    assert not await waits(db, workers, draft)


async def test_a_meeting_moved_ahead_after_its_room_closed_gets_a_new_link(
    db: DatabaseAccess,
) -> None:
    store, user, _ = await seed(db)
    events = calendar_events(db, ROOMS)
    now = datetime.now(UTC)
    past = EventDraft("Созвон", now - 5 * HOUR, now - 4 * HOUR, linked_type="room")
    made = await events.create(store, user, past)
    async with db.transactions.begin(TenancyScope(user, store)) as session:
        await session.execute(
            update(RoomRecord)
            .where(RoomRecord.id == made.linked_id)
            .values(state="closed", closed_at=now, closed_by="idle")
        )

    kept = await events.update(
        store, user, made.id,
        EventDraft("Итоги", past.starts_at, past.ends_at, linked_type="room",
                   linked_id=made.linked_id),
    )  # fmt: skip
    ahead = EventDraft("Созвон", now + DAY, linked_type="room", linked_id=made.linked_id)
    moved = await events.update(store, user, made.id, ahead)
    found = await events.get(store, user, made.id)

    assert kept.linked_id == made.linked_id
    assert made.link is not None
    assert moved.link is not None
    assert moved.linked_id != made.linked_id
    assert moved.link.url != made.link.url
    assert found.link is not None
    assert found.link.url == moved.link.url
