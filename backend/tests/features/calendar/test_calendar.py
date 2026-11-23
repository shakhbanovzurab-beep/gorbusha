"""Account calendar events (G8.5)."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import exc

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.calendar.application.events import CalendarEvents, EventDraft
from gorbusha.features.calendar.contracts import CALENDAR_EVENTS
from gorbusha.features.calendar.infrastructure.records import Event
from tests.features.orders.test_send import seed
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_the_calendar_tables_exist_and_a_foreign_account_reads_nothing(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, user, _ = await seed(homes)
    events = CalendarEvents(homes.transactions, EventOutbox(EventTypes(CALENDAR_EVENTS)))
    start = datetime.now(UTC)
    made = await events.create(
        Home.RU,
        store,
        user,
        EventDraft("Planning", start, start + timedelta(hours=1), all_day=False),
    )
    assert [
        row.id for row in await events.list(Home.RU, store, start, start + timedelta(days=1))
    ] == [made.id]
    assert await events.list(Home.RU, uuid4(), start, start + timedelta(days=1)) == ()
    with pytest.raises(exc.ProgrammingError, match="row-level security"):
        async with homes.transactions.begin(TenancyScope(Home.RU, user, store)) as session:
            session.add(
                Event(
                    id=uuid4(),
                    calendar_id=uuid4(),
                    account_id=uuid4(),
                    created_by=user,
                    title="Foreign",
                    starts_at=start,
                )
            )


async def test_an_event_changes_and_cancels(homes: DatabaseAccess) -> None:
    store, user, _ = await seed(homes)
    events = CalendarEvents(homes.transactions, EventOutbox(EventTypes(CALENDAR_EVENTS)))
    start = datetime.now(UTC)
    made = await events.create(Home.RU, store, user, EventDraft("Old", start))
    moved = await events.update(
        Home.RU, store, made.id, EventDraft("New", start + timedelta(days=1), display="background")
    )
    assert (moved.title, moved.display) == ("New", "background")
    await events.delete(Home.RU, store, made.id)
    assert await events.list(Home.RU, store, start, start + timedelta(days=3)) == ()
    with pytest.raises(AppError, match="event_not_found"):
        await events.delete(Home.RU, store, made.id)


async def test_an_event_with_a_bad_window_is_refused(homes: DatabaseAccess) -> None:
    store, user, _ = await seed(homes)
    events = CalendarEvents(homes.transactions, EventOutbox(EventTypes(CALENDAR_EVENTS)))
    start = datetime.now(UTC)
    with pytest.raises(AppError, match="event_time_invalid"):
        await events.create(
            Home.RU, store, user, EventDraft("Backwards", start, start - timedelta(hours=1))
        )
