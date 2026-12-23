"""Account calendar events (G8.5)."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from prometheus_client import CollectorRegistry
from sqlalchemy import exc

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolError, ToolErrorCode
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.idempotency.metrics import EffectKeyMetrics
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.calendar.channels.agent_event_specs import CreateEvent, DeleteEvent
from gorbusha.features.calendar.channels.agent_tools import CalendarTools
from gorbusha.features.calendar.domain.events import EventDraft
from gorbusha.features.calendar.infrastructure.records import Event
from tests.features.calendar.bench import CALENDAR_OUTBOX, calendar_events
from tests.features.orders.test_send import seed
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_the_calendar_tables_exist_and_a_foreign_account_reads_nothing(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, user, _ = await seed(db)
    events = calendar_events(db)
    start = datetime.now(UTC)
    made = await events.create(
        store,
        user,
        EventDraft("Planning", start, start + timedelta(hours=1), all_day=False),
    )
    assert [row.id for row in await events.list(store, start, start + timedelta(days=1))] == [
        made.id
    ]
    assert await events.list(uuid4(), start, start + timedelta(days=1)) == ()
    with pytest.raises(exc.ProgrammingError, match="row-level security"):
        async with db.transactions.begin(TenancyScope(user, store)) as session:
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


async def test_an_event_changes_and_cancels(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    events = calendar_events(db)
    start = datetime.now(UTC)
    made = await events.create(store, user, EventDraft("Old", start))
    moved = await events.update(
        store,
        user,
        made.id,
        EventDraft("New", start + timedelta(days=1), display="background"),
    )
    assert (moved.title, moved.display) == ("New", "background")
    await events.delete(store, made.id)
    assert await events.list(store, start, start + timedelta(days=3)) == ()
    with pytest.raises(AppError, match="event_not_found"):
        await events.delete(store, made.id)


async def test_an_event_with_a_bad_window_is_refused(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    events = calendar_events(db)
    start = datetime.now(UTC)
    with pytest.raises(AppError, match="event_time_invalid"):
        await events.create(store, user, EventDraft("Backwards", start, start - timedelta(hours=1)))


async def test_leo_plans_previews_and_runs_calendar_writes_once(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    events = calendar_events(db)
    tools = CalendarTools(
        events,
        db.transactions,
        ActionItems(EffectLedger(EffectKeyMetrics(CollectorRegistry())), CALENDAR_OUTBOX),
    )
    context = ToolContext(
        TenancyScope(user, store),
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
    left = await events.list(store, start - timedelta(hours=1), start + timedelta(days=1))
    assert left == ()

    personal = ToolContext(TenancyScope(user), uuid4(), datetime.now(UTC) + timedelta(minutes=1))
    refused = await tools.plan_create(CreateEvent(title="Planning", starts_at=start), personal)
    assert isinstance(refused, ToolError)
    assert refused.code is ToolErrorCode.FORBIDDEN


async def test_leo_names_the_broken_field_and_hides_a_foreign_event(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    ledger = EffectLedger(EffectKeyMetrics(CollectorRegistry()))
    tools = CalendarTools(
        calendar_events(db), db.transactions, ActionItems(ledger, CALENDAR_OUTBOX)
    )
    context = ToolContext(
        TenancyScope(user, store), uuid4(), datetime.now(UTC) + timedelta(minutes=1)
    )
    start = datetime.now(UTC) + timedelta(days=1)

    backwards = await tools.plan_create(
        CreateEvent(title="Planning", starts_at=start, ends_at=start - timedelta(hours=1)), context
    )
    unknown = await tools.plan_delete(DeleteEvent(event_id=uuid4()), context)

    assert backwards == ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"ends_at": "invalid"})
    assert unknown == ToolError(ToolErrorCode.NOT_FOUND)
