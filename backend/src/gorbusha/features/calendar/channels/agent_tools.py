"""Leo's `calendar` toolset: the account's events, and making or changing them (G8.5).

`calendar.events` reads the next days. The three writes freeze one event — its fields or
its id — when the card is proposed and run only through the Action Gateway, once per item
key: the card shows the action, the title and the time before the person approves it.
"""

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, Field, JsonValue

from gorbusha.core.agent_tools.bindings import ReadTool, WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import (
    PlannedEffect,
    Preview,
    ToolError,
    ToolErrorCode,
    ToolResult,
)
from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.features.calendar.application.events import CalendarEvents, EventDraft
from gorbusha.features.calendar.channels import agent_previews as words

TOOLSET: Final = "calendar"
BUDGET: Final = 3_500
CALENDAR_DOMAIN: Final = ("calendar",)


class Strict(BaseModel):
    model_config = {"extra": "forbid"}


class EventsArgs(Strict):
    days_ahead: int = Field(default=14, ge=1, le=90, description="How many days from now to read.")


class EventItem(BaseModel):
    id: str = Field(description="The event's id.")
    title: str = Field(description="The event's title.")
    description: str = Field(description="Its description.")
    starts_at: datetime = Field(description="When it starts.")
    ends_at: datetime | None = Field(description="When it ends; null when open-ended.")
    all_day: bool = Field(description="Whether it is an all-day event.")


class EventsOutput(BaseModel):
    events: list[EventItem] = Field(description="Events in the window, earliest first.")


class EventFields(Strict):
    title: str = Field(min_length=1, max_length=200, description="The event's title.")
    starts_at: datetime = Field(description="When it starts, with the time zone.")
    ends_at: datetime | None = Field(
        default=None, description="When it ends; null for an open-ended event."
    )
    all_day: bool = Field(default=False, description="Whether it lasts the whole day.")
    description: str = Field(default="", max_length=10_000, description="Its details.")
    display: Literal["auto", "background"] = Field(
        default="auto", description="auto for a normal event, background for a busy block."
    )


class CreateEvent(EventFields):
    """One event to create."""


class UpdateEvent(EventFields):
    event_id: UUID = Field(description="The id of an event the account may read.")


class DeleteEvent(Strict):
    event_id: UUID = Field(description="The id of an event the account may read.")


class EventChanged(BaseModel):
    event_id: UUID = Field(description="The event's id.")
    title: str = Field(description="Its title.")
    starts_at: datetime = Field(description="When it starts.")
    ends_at: datetime | None = Field(description="When it ends; null when open-ended.")


class EventDeleted(BaseModel):
    event_id: UUID = Field(description="The event that is gone.")


def _draft(fields: EventFields) -> EventDraft:
    return EventDraft(
        title=fields.title,
        starts_at=fields.starts_at,
        ends_at=fields.ends_at,
        all_day=fields.all_day,
        description=fields.description,
        display=fields.display,
    )


def _check(draft: EventDraft) -> str | None:
    if not 1 <= len(draft.title.strip()) <= 200:
        return "title"
    if draft.ends_at is not None and draft.ends_at < draft.starts_at:
        return "ends_at"
    if draft.display not in {"auto", "background"}:
        return "display"
    return None


def _data(action: str, fields: EventFields, event_id: UUID | None = None) -> dict[str, JsonValue]:
    return {
        "action": action,
        "event_id": None if event_id is None else str(event_id),
        "title": fields.title,
        "starts_at": fields.starts_at.isoformat(),
        "ends_at": None if fields.ends_at is None else fields.ends_at.isoformat(),
        "all_day": fields.all_day,
        "description": fields.description,
        "display": fields.display,
    }


def _fields(data: Mapping[str, JsonValue]) -> EventFields:
    return EventFields(
        title=str(data["title"]),
        starts_at=datetime.fromisoformat(str(data["starts_at"])),
        ends_at=(
            None if data.get("ends_at") is None else datetime.fromisoformat(str(data["ends_at"]))
        ),
        all_day=bool(data.get("all_day")),
        description=str(data.get("description") or ""),
        display=str(data.get("display") or "auto"),  # type: ignore[arg-type]
    )


def _event_id(data: Mapping[str, JsonValue]) -> UUID | None:
    raw = data.get("event_id")
    return None if raw is None else UUID(str(raw))


READ_EVENTS: Final = ToolSpec(
    name="calendar.events",
    toolset=TOOLSET,
    description=(
        "Read the account's calendar for the next days: events with their titles, times and "
        "descriptions, earliest first. Use it for questions about the schedule, upcoming "
        "meetings and what is planned."
    ),
    input=EventsArgs,
    output=EventsOutput,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=5),
)


def _write[I: BaseModel, O: BaseModel](
    name: str, description: str, models: tuple[type[I], type[O]], reversibility: Reversibility
) -> ToolSpec[I, O]:
    return ToolSpec(
        name=name,
        toolset=TOOLSET,
        description=description,
        input=models[0],
        output=models[1],
        effect=ToolEffect.WRITE,
        reversibility=reversibility,
        result_budget=600,
        timeout=timedelta(seconds=10),
        invalidates=CALENDAR_DOMAIN,
        previews=(words.EVENT,),
    )


CREATE: Final = _write(
    "calendar.create",
    "Create an event in the account's calendar. The person approves a card with its title "
    "and time first.",
    (CreateEvent, EventChanged),
    Reversibility.REVERSIBLE,
)
UPDATE: Final = _write(
    "calendar.update",
    "Change an event's title, time, details or all-day flag. The event is read first and the "
    "person approves the new fields.",
    (UpdateEvent, EventChanged),
    Reversibility.REVERSIBLE,
)
DELETE: Final = _write(
    "calendar.delete",
    "Cancel an event of the account's calendar. The person approves a card with its title and "
    "time first.",
    (DeleteEvent, EventDeleted),
    Reversibility.IRREVERSIBLE,
)
CALENDAR_TOOLS: Final = (READ_EVENTS, CREATE, UPDATE, DELETE)


class CalendarTools:
    """Reads, plans, previews and executes the calendar's tools."""

    def __init__(
        self,
        events: CalendarEvents,
        transactions: HomeTransactions,
        items: ActionItems,
    ) -> None:
        self._events = events
        self._transactions = transactions
        self._items = items

    def bound(
        self,
    ) -> tuple[
        ReadTool[EventsArgs, EventsOutput],
        WriteTool[CreateEvent, EventChanged],
        WriteTool[UpdateEvent, EventChanged],
        WriteTool[DeleteEvent, EventDeleted],
    ]:
        """The four tools."""
        return (
            ReadTool(READ_EVENTS, self.list_events),
            WriteTool(CREATE, self.plan_create, self.preview, self.execute_create),
            WriteTool(UPDATE, self.plan_update, self.preview, self.execute_update),
            WriteTool(DELETE, self.plan_delete, self.preview, self.execute_delete),
        )

    async def list_events(
        self, arguments: EventsArgs, context: ToolContext
    ) -> ToolResult[EventsOutput]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        start = datetime.now(UTC)
        found = await self._events.list(
            context.scope.home, org, start, start + timedelta(days=arguments.days_ahead)
        )
        return ToolResult(
            EventsOutput(
                events=[
                    EventItem(
                        id=str(item.id),
                        title=item.title,
                        description=item.description,
                        starts_at=item.starts_at,
                        ends_at=item.ends_at,
                        all_day=item.all_day,
                    )
                    for item in found
                ]
            )
        )

    async def plan_create(
        self, arguments: CreateEvent, context: ToolContext
    ) -> PlannedEffect | ToolError:
        problem = _check(_draft(arguments))
        if problem is not None:
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {problem: "invalid"})
        org = context.scope.org_id
        if org is None:
            return ToolError(ToolErrorCode.FORBIDDEN)
        data = _data("create", arguments)
        return PlannedEffect(("calendar",), data, org_id=org)

    async def plan_update(
        self, arguments: UpdateEvent, context: ToolContext
    ) -> PlannedEffect | ToolError:
        problem = _check(_draft(arguments))
        if problem is not None:
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {problem: "invalid"})
        org = context.scope.org_id
        if org is None:
            return ToolError(ToolErrorCode.FORBIDDEN)
        try:
            await self._events.get(context.scope.home, org, arguments.event_id)
        except Exception:  # noqa: BLE001 — a missing or foreign event is the same refusal
            return ToolError(ToolErrorCode.NOT_FOUND)
        data = _data("update", arguments, arguments.event_id)
        return PlannedEffect((str(arguments.event_id),), data, org_id=org)

    async def plan_delete(
        self, arguments: DeleteEvent, context: ToolContext
    ) -> PlannedEffect | ToolError:
        org = context.scope.org_id
        if org is None:
            return ToolError(ToolErrorCode.FORBIDDEN)
        try:
            found = await self._events.get(context.scope.home, org, arguments.event_id)
        except Exception:  # noqa: BLE001
            return ToolError(ToolErrorCode.NOT_FOUND)
        fields = EventFields(
            title=found.title,
            starts_at=found.starts_at,
            ends_at=found.ends_at,
            all_day=found.all_day,
            description=found.description,
            display=found.display,  # type: ignore[arg-type]
        )
        data = _data("delete", fields, arguments.event_id)
        return PlannedEffect((str(arguments.event_id),), data, org_id=org)

    async def preview(self, planned: PlannedEffect, context: ToolContext) -> Preview:
        del context
        data = dict(planned.data)
        return Preview(
            words.EVENT.key,
            {
                "action": str(data.get("action")),
                "title": str(data.get("title")),
                "when": str(data.get("starts_at")),
            },
        )

    async def execute_create(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[EventChanged]:
        org = context.scope.org_id
        user = context.scope.user_id
        if org is None or user is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        data = dict(planned.data)
        fields = _fields(data)

        async with self._transactions.begin(context.scope) as session:

            async def effect() -> EventChanged:
                made = await self._events.create(context.scope.home, org, user, _draft(fields))
                return EventChanged(
                    event_id=made.id,
                    title=made.title,
                    starts_at=made.starts_at,
                    ends_at=made.ends_at,
                )

            outcome = await self._items.once(session, (key, CREATE.name, 1), EventChanged, effect)
        return ToolResult(outcome)

    async def execute_update(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[EventChanged]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        data = dict(planned.data)
        fields = _fields(data)
        event_id = _event_id(data)
        if event_id is None:
            return ToolResult.failed(ToolErrorCode.INVALID_ARGUMENTS)
        async with self._transactions.begin(context.scope) as session:

            async def effect() -> EventChanged:
                changed = await self._events.update(
                    context.scope.home, org, event_id, _draft(fields)
                )
                return EventChanged(
                    event_id=changed.id,
                    title=changed.title,
                    starts_at=changed.starts_at,
                    ends_at=changed.ends_at,
                )

            outcome = await self._items.once(session, (key, UPDATE.name, 1), EventChanged, effect)
        return ToolResult(outcome)

    async def execute_delete(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[EventDeleted]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        event_id = _event_id(dict(planned.data))
        if event_id is None:
            return ToolResult.failed(ToolErrorCode.INVALID_ARGUMENTS)
        async with self._transactions.begin(context.scope) as session:

            async def effect() -> EventDeleted:
                await self._events.delete(context.scope.home, org, event_id)
                return EventDeleted(event_id=event_id)

            outcome = await self._items.once(session, (key, DELETE.name, 1), EventDeleted, effect)
        return ToolResult(outcome)
