"""The reminder sweep: one delivery per occurrence, none lost at a page boundary (G8.5)."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest

from gorbusha.core.config.roles import ProcessRole
from gorbusha.features.calendar.application import reminders as reminders_module
from gorbusha.features.calendar.application.events import (
    EventDraft,
    RecurrenceDraft,
)
from gorbusha.features.calendar.application.reminders import CalendarReminders
from tests.features.calendar.test_planner import events_of
from tests.features.orders.test_send import seed
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_url,
)
from tests.harness.run_slot import RunSlot


@pytest.fixture
async def workers(run_slot: RunSlot) -> AsyncIterator[DatabaseAccess]:
    """A worker's view of the same database: the reminder sweep may read every account."""
    async with open_database_access(
        slot_url(run_slot), ProcessShape(ProcessRole.WORKERS)
    ) as access:
        await access.gate.verify_at_start()
        yield access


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


async def test_a_page_that_ends_inside_an_event_loses_none_of_its_reminders(
    db: DatabaseAccess, workers: DatabaseAccess, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(reminders_module, "PAGE", 2)
    store, user, _ = await seed(db)
    now = datetime(2026, 1, 1, 9, 0, tzinfo=UTC)
    starts_at = now + timedelta(minutes=20)
    draft = EventDraft("Приёмка", starts_at, starts_at + timedelta(hours=1), reminders=(20, 25, 30))
    await events_of(db).create(store, user, draft)

    assert await CalendarReminders(workers.transactions, lambda: now).sweep() == 3


async def test_the_sweep_does_not_read_the_reminders_of_past_events(
    db: DatabaseAccess, workers: DatabaseAccess
) -> None:
    store, user, _ = await seed(db)
    now = datetime(2026, 1, 1, 9, 0, tzinfo=UTC)
    past = now - timedelta(days=30)
    draft = EventDraft("Прошлая встреча", past, past + timedelta(hours=1), reminders=(10,))
    await events_of(db).create(store, user, draft)
    due = await CalendarReminders(workers.transactions, lambda: now)._page(now, None)

    assert due == []
