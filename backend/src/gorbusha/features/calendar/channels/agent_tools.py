"""Leo's `calendar` toolset: the account's events (G8.5).

One read of the account's calendar over the next days. The account comes from the thread,
never from the model, so a question asked in one account never reads another's calendar.
"""

from datetime import UTC, datetime, timedelta
from typing import Final

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.features.calendar.application.events import CalendarEvents

TOOLSET: Final = "calendar"
BUDGET: Final = 3_500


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


EVENTS: Final = ToolSpec(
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
CALENDAR_TOOLS: Final = (EVENTS,)


def calendar_tools(
    transactions: HomeTransactions, outbox: EventOutbox
) -> tuple[ReadTool[EventsArgs, EventsOutput], ...]:
    events = CalendarEvents(transactions, outbox)

    async def list_events(arguments: EventsArgs, context: ToolContext) -> ToolResult[EventsOutput]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        start = datetime.now(UTC)
        found = await events.list(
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

    return (ReadTool(EVENTS, list_events),)
