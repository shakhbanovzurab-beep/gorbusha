"""The calendar's HTTP contract (`/v1/calendar/events`, G8.5)."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.calendar.application.events import CalendarEvents, EventDraft, EventFacts
from gorbusha.features.calendar.channels.http.access import CalendarAccess, require_calendar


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

    def draft(self) -> EventDraft:
        return EventDraft(
            title=self.title,
            starts_at=self.starts_at,
            ends_at=self.ends_at,
            all_day=self.all_day,
            description=self.description,
            display=self.display,
            group_id=self.group_id,
        )


class EventOut(BaseModel):
    id: UUID
    title: str
    description: str
    starts_at: datetime
    ends_at: datetime | None
    all_day: bool
    display: str
    group_id: str | None
    created_at: datetime
    updated_at: datetime


def event_out(facts: EventFacts) -> EventOut:
    return EventOut(
        id=facts.id,
        title=facts.title,
        description=facts.description,
        starts_at=facts.starts_at,
        ends_at=facts.ends_at,
        all_day=facts.all_day,
        display=facts.display,
        group_id=facts.group_id,
        created_at=facts.created_at,
        updated_at=facts.updated_at,
    )


def build_calendar_router(
    events: CalendarEvents, transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    """The account's events between two moments."""
    router = APIRouter(prefix="/v1/calendar", tags=["calendar"])
    access = require_calendar(transactions, ports)

    @router.get("/events")
    async def list_events(
        who: Annotated[CalendarAccess, Depends(access)],
        start: Annotated[datetime, Query(alias="from")],
        end: Annotated[datetime, Query(alias="to")],
    ) -> list[EventOut]:
        """Events overlapping [from, to), earliest first."""
        return [event_out(row) for row in await events.list(who.home, who.account_id, start, end)]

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
        return event_out(await events.update(who.home, who.account_id, event_id, body.draft()))

    @router.delete("/events/{event_id}", status_code=204)
    async def cancel_event(
        who: Annotated[CalendarAccess, Depends(access)], event_id: UUID
    ) -> Response:
        """Cancel the event."""
        await events.delete(who.home, who.account_id, event_id)
        return Response(status_code=204)

    return router
