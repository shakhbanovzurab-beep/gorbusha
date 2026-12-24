"""A meeting's room follows its event: renaming the event renames the meeting."""

import uuid
from dataclasses import replace
from datetime import UTC, datetime, timedelta

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.calendar.domain.events import EventDraft
from gorbusha.features.meetings.application.event_rooms import EventRooms
from gorbusha.features.meetings.contracts import ROOM_LINKS
from gorbusha.features.meetings.infrastructure.room_records import RoomRecord
from tests.features.calendar.bench import calendar_events
from tests.features.meetings.room_kit import add_room, room_row
from tests.features.orders.test_send import seed
from tests.harness.database_access import DatabaseAccess

ROOMS = ROOM_LINKS.bind(EventRooms("https://example.test"))
STARTS = datetime.now(UTC) + timedelta(days=2)


async def title_of(db: DatabaseAccess, owner: uuid.UUID, org: uuid.UUID, room: uuid.UUID) -> object:
    """The room's title as the meeting shows it."""
    async with db.transactions.begin(TenancyScope(owner, org), read_only=True) as session:
        record = await session.get(RoomRecord, room)
    assert record is not None
    return record.title


async def test_a_renamed_and_moved_event_keeps_its_link_and_renames_the_meeting(
    db: DatabaseAccess,
) -> None:
    store, user, _ = await seed(db)
    events = calendar_events(db, ROOMS)
    made = await events.create(store, user, EventDraft("Созвон", STARTS, linked_type="room"))
    assert made.linked_id is not None
    draft = EventDraft("Поставка из Китая", STARTS + timedelta(hours=3), linked_type="room")

    changed = await events.update(store, user, made.id, replace(draft, linked_id=made.linked_id))
    listed = await events.list(store, STARTS - timedelta(days=1), STARTS + timedelta(days=1))

    assert (changed.id, changed.linked_id) == (made.id, made.linked_id)
    assert [(item.id, item.title, item.starts_at) for item in listed] == [
        (made.id, draft.title, draft.starts_at)
    ]
    assert await title_of(db, user, store, made.linked_id) == draft.title


async def test_an_event_never_renames_a_room_made_on_its_own(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    events = calendar_events(db, ROOMS)
    room = await add_room(db, room_row(user, store, title="Планёрка"), with_kept=False)
    draft = EventDraft("Созвон", STARTS, linked_type="room", linked_id=room.id)

    made = await events.create(store, user, draft)
    await events.update(store, user, made.id, replace(draft, title="Итоги"))

    assert await title_of(db, user, store, room.id) == "Планёрка"
