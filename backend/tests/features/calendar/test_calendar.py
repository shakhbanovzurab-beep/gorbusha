"""Account calendar events (G8.5)."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from prometheus_client import CollectorRegistry
from sqlalchemy import exc

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.events import ActionItemExecuted
from gorbusha.core.agent_tools.results import ToolError, ToolErrorCode
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.idempotency.metrics import EffectKeyMetrics
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.calendar.application.events import CalendarEvents, EventDraft
from gorbusha.features.calendar.channels.agent_tools import (
    CalendarTools,
    CreateEvent,
    DeleteEvent,
)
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
        Home.RU,
        store,
        user,
        made.id,
        EventDraft("New", start + timedelta(days=1), display="background"),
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


async def test_leo_plans_previews_and_runs_calendar_writes_once(homes: DatabaseAccess) -> None:
    store, user, _ = await seed(homes)
    outbox = EventOutbox(EventTypes((*CALENDAR_EVENTS, ActionItemExecuted)))
    events = CalendarEvents(homes.transactions, outbox)
    tools = CalendarTools(
        events,
        homes.transactions,
        ActionItems(EffectLedger(EffectKeyMetrics(CollectorRegistry())), outbox),
    )
    context = ToolContext(
        TenancyScope(Home.RU, user, store),
        uuid4(),
        datetime.now(UTC) + timedelta(minutes=1),
    )
    start = datetime.now(UTC) + timedelta(days=1)

    plan = await tools.plan_create(
        CreateEvent(title="Planning", starts_at=start, ends_at=start + timedelta(hours=1)),
        context,
    )
    assert not isinstance(plan, ToolError)
    preview = await tools.preview(plan, context)
    made = await tools.execute_create(plan, context, "calendar-item-1")
    again = await tools.execute_create(plan, context, "calendar-item-1")
    assert preview.key == "agent.calendar.event"
    assert made.output is not None
    assert again.output is not None
    assert made.output.event_id == again.output.event_id

    removed = await tools.plan_delete(DeleteEvent(event_id=made.output.event_id), context)
    assert not isinstance(removed, ToolError)
    gone = await tools.execute_delete(removed, context, "calendar-item-2")
    assert gone.output is not None
    left = await events.list(Home.RU, store, start - timedelta(hours=1), start + timedelta(days=1))
    assert left == ()

    personal = ToolContext(
        TenancyScope(Home.RU, user), uuid4(), datetime.now(UTC) + timedelta(minutes=1)
    )
    refused = await tools.plan_create(CreateEvent(title="Planning", starts_at=start), personal)
    assert isinstance(refused, ToolError)
    assert refused.code is ToolErrorCode.FORBIDDEN
