"""Leo's `calendar` toolset: the account's events, and making or changing them (G8.5).

`calendar.events` reads the next days. The three writes freeze one event — its fields or
its id — when the card is proposed and run only through the Action Gateway, once per item
key: the card shows the action, the title and the time before the person approves it.
"""

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from uuid import UUID

from pydantic import JsonValue

from gorbusha.core.agent_tools.bindings import ReadTool, WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import (
    PlannedEffect,
    Preview,
    ToolError,
    ToolErrorCode,
    ToolResult,
)
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.kernel.errors import AppError
from gorbusha.features.calendar.application.event_facts import EventFacts, draft_of
from gorbusha.features.calendar.application.events import CalendarEvents
from gorbusha.features.calendar.channels import agent_previews as words
from gorbusha.features.calendar.channels.agent_event_drafts import (
    changed_draft,
    frozen_change,
    new_draft,
    refused,
    refused_change,
    shown_start,
)
from gorbusha.features.calendar.channels.agent_event_specs import (
    CREATE,
    DELETE,
    READ_EVENTS,
    UPDATE,
    CreateEvent,
    DeleteEvent,
    EventChanged,
    EventDeleted,
    EventFields,
    EventItem,
    EventsArgs,
    EventsOutput,
    UpdateEvent,
)
from gorbusha.features.calendar.domain.events import EventDraft


def _data(action: str, fields: EventFields, event_id: UUID | None = None) -> dict[str, JsonValue]:
    """The frozen event of a card: its action, its id and every field."""
    return {
        **fields.model_dump(mode="json", include=set(EventFields.model_fields)),
        "action": action,
        "event_id": None if event_id is None else str(event_id),
    }


def _fields(data: Mapping[str, JsonValue]) -> EventFields:
    """The fields a card froze."""
    return EventFields.model_validate(
        {name: data[name] for name in EventFields.model_fields if name in data}
    )


def _changed(facts: EventFacts) -> EventChanged:
    return EventChanged(
        event_id=facts.id, title=facts.title, starts_at=facts.starts_at, ends_at=facts.ends_at
    )


def _account(context: ToolContext) -> tuple[UUID, UUID] | None:
    """The account and the person the call acts for; a personal chat has no calendar."""
    org, user = context.scope.org_id, context.scope.user_id
    return None if org is None or user is None else (org, user)


class CalendarTools:
    """Reads, plans, previews and executes the calendar's tools."""

    def __init__(
        self, events: CalendarEvents, transactions: Transactions, items: ActionItems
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
        found = await self._events.list(org, start, start + timedelta(days=arguments.days_ahead))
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
                        category_id=item.category_id,
                        category_name=item.category_name,
                        priority=item.priority,
                        repeats=item.recurrence is not None,
                        reminders=list(item.reminders),
                    )
                    for item in found
                ]
            )
        )

    async def plan_create(
        self, arguments: CreateEvent, context: ToolContext
    ) -> PlannedEffect | ToolError:
        """Freeze the new event's fields."""
        invalid = refused(new_draft(arguments))
        if invalid is not None:
            return invalid
        org = context.scope.org_id
        if org is None:
            return ToolError(ToolErrorCode.FORBIDDEN)
        return PlannedEffect(("calendar",), _data("create", arguments), org_id=org)

    async def plan_update(
        self, arguments: UpdateEvent, context: ToolContext
    ) -> PlannedEffect | ToolError:
        """Freeze what changes in an event the account may read, and only that."""
        found = await self._event(arguments.event_id, context)
        if isinstance(found, ToolError):
            return found
        stored = draft_of(found)
        invalid = refused_change(stored, arguments)
        if invalid is not None:
            return invalid
        when = arguments.starts_at or shown_start(stored, arguments)
        data: dict[str, JsonValue] = {
            "action": "update",
            "event_id": str(arguments.event_id),
            "title": arguments.title or stored.title,
            "starts_at": when.isoformat(),
            "change": arguments.model_dump(mode="json", exclude_none=True),
        }
        return PlannedEffect((str(arguments.event_id),), data, org_id=context.scope.org_id)

    async def plan_delete(
        self, arguments: DeleteEvent, context: ToolContext
    ) -> PlannedEffect | ToolError:
        """Freeze the event to cancel, with the title and time its card shows."""
        found = await self._event(arguments.event_id, context)
        if isinstance(found, ToolError):
            return found
        fields = EventFields.model_validate(
            {
                "title": found.title,
                "starts_at": found.starts_at,
                "ends_at": found.ends_at,
                "all_day": found.all_day,
                "description": found.description,
                "display": found.display,
            }
        )
        data = _data("delete", fields, arguments.event_id)
        return PlannedEffect((str(arguments.event_id),), data, org_id=context.scope.org_id)

    async def _event(self, event_id: UUID, context: ToolContext) -> EventFacts | ToolError:
        """The event, or the one refusal for a missing and a foreign one."""
        account = _account(context)
        if account is None:
            return ToolError(ToolErrorCode.FORBIDDEN)
        try:
            return await self._events.get(*account, event_id)
        except AppError:
            return ToolError(ToolErrorCode.NOT_FOUND)

    async def preview(self, planned: PlannedEffect, context: ToolContext) -> Preview:
        """The card: the action, the event and its time."""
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
        """Create the event once per item key."""
        account = _account(context)
        if account is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        draft = new_draft(_fields(planned.data))

        async def effect() -> EventChanged:
            return _changed(await self._events.create(*account, draft))

        async with self._transactions.begin(context.scope) as session:
            outcome = await self._items.once(session, (key, CREATE.name, 1), EventChanged, effect)
        return ToolResult(outcome)

    async def execute_update(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[EventChanged]:
        """Change the event once per item key."""
        account = _account(context)
        if account is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        change = frozen_change(planned.data)

        def laid_over(stored: EventDraft) -> EventDraft:
            return changed_draft(stored, change)

        async def effect() -> EventChanged:
            return _changed(await self._events.amend(*account, change.event_id, laid_over))

        async with self._transactions.begin(context.scope) as session:
            outcome = await self._items.once(session, (key, UPDATE.name, 1), EventChanged, effect)
        return ToolResult(outcome)

    async def execute_delete(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[EventDeleted]:
        """Cancel the event once per item key."""
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        event_id = _event_id(planned.data)
        if event_id is None:
            return ToolResult.failed(ToolErrorCode.INVALID_ARGUMENTS)

        async def effect() -> EventDeleted:
            await self._events.delete(org, event_id)
            return EventDeleted(event_id=event_id)

        async with self._transactions.begin(context.scope) as session:
            outcome = await self._items.once(session, (key, DELETE.name, 1), EventDeleted, effect)
        return ToolResult(outcome)


def _event_id(data: Mapping[str, JsonValue]) -> UUID | None:
    raw = data.get("event_id")
    return None if raw is None else UUID(str(raw))
