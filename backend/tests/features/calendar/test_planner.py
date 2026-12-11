"""The planner's categories, series, reminders and platform links (G8.5 upgrade)."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.calendar.application.categories import CalendarCategories
from gorbusha.features.calendar.application.events import (
    CalendarEvents,
    EventDraft,
    RecurrenceDraft,
)
from gorbusha.features.calendar.application.link_options import CalendarLinkOptions
from gorbusha.features.calendar.application.reminders import CalendarReminders
from gorbusha.features.calendar.contracts import CALENDAR_EVENTS
from gorbusha.features.calendar.infrastructure.records import Calendar, Event
from gorbusha.features.meetings.application.event_rooms import EventRooms
from gorbusha.features.meetings.contracts import ROOM_LINKS
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind, Viewer
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.features.orders.test_send import seed
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_url,
)
from tests.harness.run_slot import RunSlot


def events_of(db: DatabaseAccess, ports: PortDirectory | None = None) -> CalendarEvents:
    return CalendarEvents(db.transactions, EventOutbox(EventTypes(CALENDAR_EVENTS)), ports)


@pytest.fixture
async def workers(run_slot: RunSlot) -> AsyncIterator[DatabaseAccess]:
    """A worker's view of the same database: the reminder sweep may read every account."""
    async with open_database_access(
        slot_url(run_slot), ProcessShape(ProcessRole.WORKERS)
    ) as access:
        await access.gate.verify_at_start()
        yield access


async def test_categories_start_with_defaults_and_change(db: DatabaseAccess) -> None:
    store, _, _ = await seed(db)
    categories = CalendarCategories(db.transactions)
    defaults = await categories.list(store)
    assert len(defaults) == 6
    assert await categories.list(store) == defaults

    made = await categories.create(store, "Поездки", "#112233")
    renamed = await categories.update(store, made.id, "Командировки", "#445566")
    assert (renamed.name, renamed.color) == ("Командировки", "#445566")
    with pytest.raises(AppError, match="calendar_category_exists"):
        await categories.create(store, "Командировки", "#112233")
    with pytest.raises(AppError, match="calendar_category_color_invalid"):
        await categories.create(store, "Отпуск", "blue")
    await categories.delete(store, made.id)
    assert made.id not in {item.id for item in await categories.list(store)}


async def test_an_event_carries_its_planner_fields(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    events = events_of(db)
    category = (await CalendarCategories(db.transactions).list(store))[0]
    start = datetime.now(UTC) + timedelta(days=1)
    made = await events.create(
        store,
        user,
        EventDraft(
            "Встреча с поставщиком",
            start,
            start + timedelta(hours=1),
            description="Обсудить цены",
            color="#123456",
            category_id=category.id,
            priority="high",
            reminders=(30, 5),
        ),
    )
    assert made.category_name == category.name
    assert made.category_color == category.color
    assert (made.priority, made.reminders) == ("high", (5, 30))

    found = await events.get(store, user, made.id)
    assert (found.color, found.category_id) == ("#123456", category.id)
    assert found.link is None

    changed = await events.update(
        store, user, made.id, EventDraft("Встреча", start, priority="low")
    )
    assert (changed.priority, changed.reminders, changed.category_id) == ("low", (), None)


async def test_a_series_keeps_its_wall_clock_across_dst(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    calendar_id = uuid4()
    async with db.transactions.begin(TenancyScope(user, store)) as session:
        session.add(
            Calendar(
                id=calendar_id,
                account_id=store,
                name="Календарь",
                timezone="America/New_York",
                is_default=True,
            )
        )
    events = events_of(db)
    start = datetime(2026, 3, 7, 14, 0, tzinfo=UTC)
    made = await events.create(
        store,
        user,
        EventDraft(
            "Standup",
            start,
            start + timedelta(minutes=15),
            recurrence=RecurrenceDraft("daily", count=3),
        ),
    )
    found = await events.list(
        store, datetime(2026, 3, 7, tzinfo=UTC), datetime(2026, 3, 11, tzinfo=UTC)
    )
    assert [item.starts_at for item in found] == [
        datetime(2026, 3, 7, 14, 0, tzinfo=UTC),
        datetime(2026, 3, 8, 13, 0, tzinfo=UTC),
        datetime(2026, 3, 9, 13, 0, tzinfo=UTC),
    ]
    assert {item.series_id for item in found} == {made.id}
    assert len({item.occurrence_id for item in found}) == 3


async def test_reminders_become_one_delivery_per_occurrence(
    db: DatabaseAccess, workers: DatabaseAccess
) -> None:
    store, user, _ = await seed(db)
    now = datetime(2026, 1, 1, 9, 0, tzinfo=UTC)
    events = events_of(db)
    made = await events.create(
        store,
        user,
        EventDraft(
            "Планёрка",
            now + timedelta(minutes=30),
            now + timedelta(hours=1),
            reminders=(30,),
            recurrence=RecurrenceDraft("daily", count=2),
        ),
    )
    reminders = CalendarReminders(workers.transactions, lambda: now)
    assert await reminders.sweep() == 1
    assert await reminders.sweep() == 0
    pending = await reminders.pending(store)
    assert [item.event_id for item in pending] == [made.id]
    assert pending[0].starts_at == now + timedelta(minutes=30)
    await reminders.acknowledge(store, pending[0].id)
    assert await reminders.pending(store) == ()

    tomorrow = now + timedelta(days=1)
    later = CalendarReminders(workers.transactions, lambda: tomorrow)
    assert await later.sweep() == 1
    assert (await later.pending(store))[0].starts_at == tomorrow + timedelta(minutes=30)


async def test_links_resolve_to_a_real_platform_object(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    ports = PortDirectory()
    ports.install([ACCOUNT_READER.bind(AccountDirectory())])
    events = events_of(db, ports)
    start = datetime.now(UTC) + timedelta(days=2)
    other = await events.create(store, user, EventDraft("Созвон", start))
    linked = await events.create(
        store,
        user,
        EventDraft(
            "Подготовка",
            start,
            linked_type="event",
            linked_id=other.id,
        ),
    )
    assert linked.link is not None
    assert (linked.link.title, linked.link.type) == ("Созвон", "event")
    assert linked.link.url == f"/store/calendar?event={other.id}"

    with pytest.raises(AppError, match="calendar_link_not_found"):
        await events.create(
            store,
            user,
            EventDraft("Чужое", start, linked_type="event", linked_id=uuid4()),
        )
    with pytest.raises(AppError, match="calendar_link_type_invalid"):
        await events.create(
            store,
            user,
            EventDraft("Странное", start, linked_type="spaceship", linked_id=uuid4()),
        )


async def test_link_choices_name_the_objects(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    events = events_of(db)
    start = datetime.now(UTC) + timedelta(days=1)
    made = await events.create(store, user, EventDraft("Планирование", start))
    options = CalendarLinkOptions(db.transactions, PortDirectory())
    choices = await options.list(
        Viewer(user_id=user, account_id=store),
        store,
        AccountKind.STORE,
        "event",
    )
    assert [(item.id, item.title) for item in choices] == [(made.id, "Планирование")]
    assert (
        await options.list(
            Viewer(user_id=user, account_id=store),
            store,
            AccountKind.STORE,
            "room",
        )
        == ()
    )
    with pytest.raises(AppError, match="calendar_link_type_invalid"):
        await options.list(
            Viewer(user_id=user, account_id=store),
            store,
            AccountKind.STORE,
            "spaceship",
        )


async def test_a_video_room_is_opened_once_for_an_event(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    ports = PortDirectory()
    ports.install(
        [
            ACCOUNT_READER.bind(AccountDirectory()),
            ROOM_LINKS.bind(EventRooms("https://example.test")),
        ]
    )
    events = events_of(db, ports)
    start = datetime.now(UTC) + timedelta(days=1)
    made = await events.create(store, user, EventDraft("Созвон", start, linked_type="room"))
    assert made.linked_type == "room"
    assert made.linked_id is not None
    assert made.link is not None
    assert made.link.title == "Созвон"
    assert made.link.url.startswith("https://example.test/meet/")

    again = await events.update(
        store, user, made.id, EventDraft("Созвон", start, linked_type="room")
    )
    assert again.linked_id == made.linked_id

    found = await events.get(store, user, made.id)
    assert found.link is not None
    assert found.link.url == made.link.url


async def test_a_series_is_stored_once(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    events = events_of(db)
    start = datetime.now(UTC) + timedelta(days=1)
    await events.create(
        store,
        user,
        EventDraft("Weekly", start, recurrence=RecurrenceDraft("weekly", interval=2, count=4)),
    )
    async with db.transactions.begin(TenancyScope(user, store), read_only=True) as session:
        rows = list(await session.scalars(Event.__table__.select()))
    assert len(rows) == 1
