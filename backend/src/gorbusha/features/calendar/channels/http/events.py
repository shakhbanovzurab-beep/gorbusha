"""The calendar's HTTP contract (`/v1/calendar/events`, G8.5 upgrade)."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.calendar.application.events import (
    CalendarEvents,
    EventDraft,
    EventFacts,
    RecurrenceDraft,
    RecurrenceFacts,
)
from gorbusha.features.calendar.channels.http.access import CalendarAccess, require_calendar


class RecurrenceIn(BaseModel):
    """How an event repeats."""

    model_config = ConfigDict(extra="forbid")

    frequency: str = Field(max_length=16)
    interval: int = Field(default=1, ge=1, le=365)
    until: datetime | None = None
    count: int | None = Field(default=None, ge=1, le=1000)


class EventIn(BaseModel):
    """One event's fields; a change replaces them."""

    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, Field(min_length=1, max_length=200)]
    starts_at: datetime
    ends_at: datetime | None = None
    all_day: bool = False
    description: Annotated[str, Field(max_length=10000)] = ""
    display: str = "auto"
    group_id: Annotated[str | None, Field(max_length=120)] = None
    color: str | None = Field(default=None, max_length=7)
    category_id: UUID | None = None
    priority: str = Field(default="none", max_length=16)
    reminders: list[int] = Field(default_factory=list, max_length=10)
    recurrence: RecurrenceIn | None = None
    linked_type: str | None = Field(default=None, max_length=24)
    linked_id: UUID | None = None

    def draft(self) -> EventDraft:
        return EventDraft(
            title=self.title,
            starts_at=self.starts_at,
            ends_at=self.ends_at,
            all_day=self.all_day,
            description=self.description,
            display=self.display,
            group_id=self.group_id,
            color=self.color,
            category_id=self.category_id,
            priority=self.priority,
            reminders=tuple(sorted(set(self.reminders))),
            recurrence=(
                None
                if self.recurrence is None
                else RecurrenceDraft(
                    frequency=self.recurrence.frequency,
                    interval=self.recurrence.interval,
                    until=self.recurrence.until,
                    count=self.recurrence.count,
                )
            ),
            linked_type=self.linked_type,
            linked_id=self.linked_id,
        )


class RecurrenceOut(BaseModel):
    frequency: str
    interval: int
    until: datetime | None
    count: int | None


class EventLinkOut(BaseModel):
    type: str
    id: UUID
    title: str
    url: str


class EventOut(BaseModel):
    id: UUID
    occurrence_id: str
    series_id: UUID | None
    title: str
    description: str
    starts_at: datetime
    ends_at: datetime | None
    all_day: bool
    display: str
    group_id: str | None
    color: str | None
    category_id: UUID | None
    category_name: str | None
    category_color: str | None
    priority: str
    reminders: list[int]
    recurrence: RecurrenceOut | None
    linked_type: str | None
    linked_id: UUID | None
    link: EventLinkOut | None
    created_at: datetime
    updated_at: datetime


def _recurrence(facts: RecurrenceFacts | None) -> RecurrenceOut | None:
    return None if facts is None else RecurrenceOut(
        frequency=facts.frequency, interval=facts.interval,
        until=facts.until, count=facts.count,
    )  # fmt: skip


def event_out(facts: EventFacts) -> EventOut:
    return EventOut(
        id=facts.id,
        occurrence_id=facts.occurrence_id,
        series_id=facts.series_id,
        title=facts.title,
        description=facts.description,
        starts_at=facts.starts_at,
        ends_at=facts.ends_at,
        all_day=facts.all_day,
        display=facts.display,
        group_id=facts.group_id,
        color=facts.color,
        category_id=facts.category_id,
        category_name=facts.category_name,
        category_color=facts.category_color,
        priority=facts.priority,
        reminders=list(facts.reminders),
        recurrence=_recurrence(facts.recurrence),
        linked_type=facts.linked_type,
        linked_id=facts.linked_id,
        link=None
        if facts.link is None
        else EventLinkOut(
            type=facts.link.type,
            id=facts.link.id,
            title=facts.link.title,
            url=facts.link.url,
        ),
        created_at=facts.created_at,
        updated_at=facts.updated_at,
    )


def build_calendar_router(
    events: CalendarEvents, transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    """The account's events between two moments, and one event's detail."""
    router = APIRouter(prefix="/v1/calendar", tags=["calendar"])
    access = require_calendar(transactions, ports)

    @router.get("/events")
    async def list_events(
        who: Annotated[CalendarAccess, Depends(access)],
        start: Annotated[datetime, Query(alias="from")],
        end: Annotated[datetime, Query(alias="to")],
        q: Annotated[str | None, Query(max_length=200)] = None,
    ) -> list[EventOut]:
        """Occurrences overlapping [from, to), earliest first, optionally matching the text."""
        return [
            event_out(row)
            for row in await events.list(who.home, who.account_id, start, end, text=q)
        ]

    @router.get("/events/{event_id}")
    async def get_event(
        who: Annotated[CalendarAccess, Depends(access)], event_id: UUID
    ) -> EventOut:
        """One event with its resolved platform link."""
        return event_out(await events.get(who.home, who.account_id, who.user_id, event_id))

    @router.post("/events", status_code=201)
    async def create_event(
        who: Annotated[CalendarAccess, Depends(access)], body: EventIn
    ) -> EventOut:
        """Create the event in the account's default calendar."""
        return event_out(await events.create(who.home, who.account_id, who.user_id, body.draft()))

    @router.patch("/events/{event_id}")
    async def change_event(
        who: Annotated[CalendarAccess, Depends(access)], event_id: UUID, body: EventIn
    ) -> EventOut:
        """Replace the event's fields."""
        return event_out(
            await events.update(who.home, who.account_id, who.user_id, event_id, body.draft())
        )

    @router.delete("/events/{event_id}", status_code=204)
    async def cancel_event(
        who: Annotated[CalendarAccess, Depends(access)], event_id: UUID
    ) -> Response:
        """Cancel the event."""
        await events.delete(who.home, who.account_id, event_id)
        return Response(status_code=204)

    return router
