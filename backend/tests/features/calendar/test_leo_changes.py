"""Leo changes only what it names in an event; the rest of the event stays (G8.5)."""

import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from prometheus_client import CollectorRegistry

from gorbusha.core.agent_tools.arguments import parse_arguments
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import PlannedEffect, ToolError, ToolErrorCode
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.idempotency.metrics import EffectKeyMetrics
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.calendar.application.event_facts import EventFacts
from gorbusha.features.calendar.application.events import CalendarEvents
from gorbusha.features.calendar.channels.agent_event_specs import UPDATE, EventsArgs
from gorbusha.features.calendar.channels.agent_tools import CalendarTools
from gorbusha.features.calendar.domain.events import EventDraft, RecurrenceDraft
from gorbusha.features.meetings.application.event_rooms import EventRooms
from gorbusha.features.meetings.contracts import ROOM_LINKS
from tests.features.calendar.bench import CALENDAR_OUTBOX, calendar_events
from tests.features.orders.test_send import seed
from tests.harness.database_access import DatabaseAccess

START = (datetime.now(UTC) + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)
HOUR = timedelta(hours=1)


@dataclass(frozen=True, slots=True)
class Desk:
    """A store's calendar with Leo's tools over it."""

    store: uuid.UUID
    user: uuid.UUID
    events: CalendarEvents
    tools: CalendarTools
    context: ToolContext

    async def meeting(self, repeat: RecurrenceDraft | None = None) -> EventFacts:
        """A video call with everything an event may carry."""
        draft = EventDraft(
            "Созвон", START, START + HOUR, description="Цены", color="#123456", priority="high",
            reminders=(5, 30), recurrence=repeat, linked_type="room",
        )  # fmt: skip
        return await self.events.create(self.store, self.user, draft)

    async def plan(self, event: EventFacts, **sent: object) -> PlannedEffect | ToolError:
        """What Leo proposes when the model sends exactly these fields."""
        arguments = parse_arguments(UPDATE, json.dumps({"event_id": str(event.id), **sent}))
        assert not isinstance(arguments, ToolError), arguments
        return await self.tools.plan_update(arguments, self.context)

    async def change(self, event: EventFacts, **sent: object) -> EventFacts:
        """The stored event after the person approves the card."""
        planned = await self.plan(event, **sent)
        assert isinstance(planned, PlannedEffect), planned
        return await self.approve(planned)

    async def approve(self, planned: PlannedEffect) -> EventFacts:
        """Run the card and read the event again."""
        done = await self.tools.execute_update(planned, self.context, uuid.uuid4().hex)
        assert done.output is not None
        return await self.events.get(self.store, self.user, done.output.event_id)


async def desk_of(db: DatabaseAccess) -> Desk:
    store, user, _ = await seed(db)
    events = calendar_events(db, ROOM_LINKS.bind(EventRooms("https://example.test")))
    items = ActionItems(EffectLedger(EffectKeyMetrics(CollectorRegistry())), CALENDAR_OUTBOX)
    context = ToolContext(TenancyScope(user, store), uuid.uuid4(), datetime.now(UTC) + HOUR)
    return Desk(store, user, events, CalendarTools(events, db.transactions, items), context)


def rest(event: EventFacts) -> tuple[object, ...]:
    """Everything a rename must not touch."""
    return (
        event.starts_at, event.ends_at, event.description, event.color, event.priority,
        event.reminders, event.recurrence, event.linked_type, event.linked_id,
    )  # fmt: skip


async def test_a_renamed_event_keeps_its_link_reminders_and_series(db: DatabaseAccess) -> None:
    desk = await desk_of(db)
    made = await desk.meeting(RecurrenceDraft("weekly", 2, count=5))

    planned = await desk.plan(made, title="Поставка", reminders=None, recurrence=None)
    assert isinstance(planned, PlannedEffect)
    card = await desk.tools.preview(planned, desk.context)
    renamed = await desk.approve(planned)

    assert made.linked_id is not None
    assert (renamed.title, rest(renamed)) == ("Поставка", rest(made))
    assert (card.params["title"], card.params["when"]) == ("Поставка", START.isoformat())


async def test_a_change_made_while_the_card_waited_is_kept(db: DatabaseAccess) -> None:
    desk = await desk_of(db)
    made = await desk.meeting()
    planned = await desk.plan(made, title="Поставка")
    assert isinstance(planned, PlannedEffect)

    await desk.change(made, reminders=[60])
    renamed = await desk.approve(planned)

    assert (renamed.title, renamed.reminders) == ("Поставка", (60,))


async def test_a_moved_event_keeps_its_length_and_its_room(db: DatabaseAccess) -> None:
    desk = await desk_of(db)
    made = await desk.meeting()

    moved = await desk.change(made, starts_at=(START + 3 * HOUR).isoformat(), linked_type="room")
    longer = await desk.change(made, ends_at=(START + 6 * HOUR).isoformat())

    assert (moved.starts_at, moved.ends_at) == (START + 3 * HOUR, START + 4 * HOUR)
    assert moved.linked_id == made.linked_id
    assert (longer.starts_at, longer.ends_at) == (START + 3 * HOUR, START + 6 * HOUR)


async def test_a_series_moves_by_as_much_as_the_turn_the_person_named(db: DatabaseAccess) -> None:
    desk = await desk_of(db)
    made = await desk.meeting(RecurrenceDraft("daily", count=5))
    third = START + timedelta(days=2)
    moved_to = (third + HOUR).isoformat()

    unclear = await desk.plan(made, starts_at=moved_to)
    moved = await desk.change(made, starts_at=moved_to, occurrence_starts_at=third.isoformat())
    read = await desk.tools.list_events(EventsArgs(days_ahead=10), desk.context)

    assert unclear == ToolError(
        ToolErrorCode.INVALID_ARGUMENTS, {"occurrence_starts_at": "required"}
    )
    assert (moved.starts_at, moved.ends_at) == (START + HOUR, START + 2 * HOUR)
    assert read.output is not None
    assert [item.starts_at for item in read.output.events] == [
        START + HOUR + timedelta(days=day) for day in range(5)
    ]
    assert all(item.repeats and item.reminders == [5, 30] for item in read.output.events)


async def test_only_what_the_person_asks_to_remove_goes(db: DatabaseAccess) -> None:
    desk = await desk_of(db)
    made = await desk.meeting(RecurrenceDraft("weekly"))

    single = await desk.change(made, clear=["recurrence", "reminders"])
    bare = await desk.change(made, clear=["ends_at", "color", "category", "link"])
    empty = await desk.plan(made)

    assert (single.recurrence, single.reminders) == (None, ())
    assert (single.linked_id, single.color) == (made.linked_id, made.color)
    assert (bare.ends_at, bare.color, bare.linked_type, bare.linked_id) == (None,) * 4
    assert (bare.title, bare.description) == (made.title, made.description)
    assert empty == ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"event": "nothing to change"})


async def test_a_card_made_before_partial_changes_still_runs(db: DatabaseAccess) -> None:
    desk = await desk_of(db)
    made = await desk.meeting()
    old = PlannedEffect(
        (str(made.id),),
        {
            "action": "update", "event_id": str(made.id), "title": "Поставка",
            "starts_at": START.isoformat(), "ends_at": None, "all_day": False,
            "linked_type": None, "linked_id": None, "recurrence": None,
        },
        org_id=desk.store,
    )  # fmt: skip

    renamed = await desk.approve(old)

    assert (renamed.title, rest(renamed)) == ("Поставка", rest(made))


async def test_an_event_keeps_a_link_whose_object_is_gone(db: DatabaseAccess) -> None:
    desk = await desk_of(db)
    target = await desk.events.create(desk.store, desk.user, EventDraft("Склад", START))
    draft = EventDraft("Подготовка", START, linked_type="event", linked_id=target.id)
    made = await desk.events.create(desk.store, desk.user, draft)
    await desk.events.delete(desk.store, target.id)

    renamed = await desk.change(made, title="Сборы")

    assert (renamed.title, renamed.linked_id, renamed.link) == ("Сборы", target.id, None)
