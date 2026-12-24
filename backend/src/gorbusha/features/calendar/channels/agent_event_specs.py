"""What Leo's calendar tools take and return, and how each describes itself (G8.5)."""

from datetime import datetime, timedelta
from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.features.calendar.channels import agent_previews as words

TOOLSET: Final = "calendar"
BUDGET: Final = 3_500
CALENDAR_DOMAIN: Final = ("calendar",)
LinkType = Literal["room", "meeting", "task", "order", "supplier", "store", "user", "note", "event"]
Clearable = Literal["ends_at", "color", "category", "reminders", "recurrence", "link"]


class Strict(BaseModel):
    """Arguments that refuse an unknown field."""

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
    category_id: UUID | None = Field(default=None, description="Its category's id, if any.")
    category_name: str | None = Field(default=None, description="Its category's name, if any.")
    priority: str = Field(default="none", description="none, low, medium or high.")
    repeats: bool = Field(default=False, description="Whether it is one turn of a series.")
    reminders: list[int] = Field(default=[], description="Minutes before it that remind.")


class EventsOutput(BaseModel):
    events: list[EventItem] = Field(description="Events in the window, earliest first.")


class RecurrenceFields(Strict):
    frequency: Literal["daily", "weekly", "monthly", "yearly"] = Field(
        description="How often it repeats."
    )
    interval: int = Field(default=1, ge=1, le=365, description="Every this many periods.")
    until: datetime | None = Field(default=None, description="The last moment it may start.")
    count: int | None = Field(default=None, ge=1, le=1000, description="How many occurrences.")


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
    color: str | None = Field(default=None, description="Its colour, #RRGGBB.")
    category_id: UUID | None = Field(default=None, description="A category id to file it under.")
    priority: Literal["none", "low", "medium", "high"] = Field(
        default="none", description="How important it is."
    )
    reminders: list[int] = Field(
        default_factory=list, max_length=10, description="Minutes before it to remind."
    )
    recurrence: RecurrenceFields | None = Field(
        default=None, description="How it repeats; null for a single event."
    )
    linked_type: LinkType | None = Field(
        default=None, description="What platform object it points at."
    )
    linked_id: UUID | None = Field(
        default=None,
        description="That object's id; null for a room, which the save opens.",
    )


class CreateEvent(EventFields):
    """One event to create."""


class UpdateEvent(Strict):
    """What changes in an event; a field that is absent or null stays as it is."""

    event_id: UUID = Field(description="The id of an event the account may read.")
    title: str | None = Field(
        default=None, min_length=1, max_length=200, description="Its new title."
    )
    starts_at: datetime | None = Field(
        default=None,
        description="Its new start, with the time zone; the end moves with it unless given.",
    )
    ends_at: datetime | None = Field(default=None, description="Its new end.")
    occurrence_starts_at: datetime | None = Field(
        default=None,
        description=(
            "Required with a new time of a repeating event: the start calendar.events shows for "
            "the turn being moved. The whole series moves with it."
        ),
    )
    all_day: bool | None = Field(default=None, description="Whether it lasts the whole day.")
    description: str | None = Field(default=None, max_length=10_000, description="Its new details.")
    display: Literal["auto", "background"] | None = Field(
        default=None, description="auto for a normal event, background for a busy block."
    )
    color: str | None = Field(default=None, description="Its new colour, #RRGGBB.")
    category_id: UUID | None = Field(default=None, description="The category to file it under.")
    priority: Literal["none", "low", "medium", "high"] | None = Field(
        default=None, description="How important it is."
    )
    reminders: list[int] | None = Field(
        default=None,
        max_length=10,
        description="Minutes before it to remind, the kept ones included.",
    )
    recurrence: RecurrenceFields | None = Field(default=None, description="How it now repeats.")
    linked_type: LinkType | None = Field(
        default=None, description="What platform object it now points at; room for a video call."
    )
    linked_id: UUID | None = Field(
        default=None, description="That object's id; absent for a new video room."
    )
    clear: list[Clearable] | None = Field(
        default=None, description="What to remove, only when the person asks for it."
    )


class DeleteEvent(Strict):
    event_id: UUID = Field(description="The id of an event the account may read.")


class EventChanged(BaseModel):
    event_id: UUID = Field(description="The event's id.")
    title: str = Field(description="Its title.")
    starts_at: datetime = Field(description="When it starts.")
    ends_at: datetime | None = Field(description="When it ends; null when open-ended.")


class EventDeleted(BaseModel):
    event_id: UUID = Field(description="The event that is gone.")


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
    "Create an event in the account's calendar.",
    (CreateEvent, EventChanged),
    Reversibility.REVERSIBLE,
)
UPDATE: Final = _write(
    "calendar.update",
    "Change an event: send only what changes, everything else stays, its video call link "
    "included. Read the event first.",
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
