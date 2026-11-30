"""Choices for a calendar event's platform link (`/v1/calendar/links`, planner upgrade)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.calendar.application.link_options import (
    CalendarLinkOptions,
    LinkChoice,
)
from gorbusha.features.calendar.channels.http.access import CalendarAccess, require_calendar


class LinkOptionOut(BaseModel):
    """One object the form may link: its id, title and a hint."""

    id: UUID
    title: str
    subtitle: str | None


class LinkOptionsOut(BaseModel):
    """The choices of one link type."""

    items: list[LinkOptionOut]


def _out(choice: LinkChoice) -> LinkOptionOut:
    return LinkOptionOut(id=choice.id, title=choice.title, subtitle=choice.subtitle)


def build_links_router(
    options: CalendarLinkOptions, transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    """List the platform objects an event may link to, by type."""
    router = APIRouter(prefix="/v1/calendar/links", tags=["calendar"])
    access = require_calendar(transactions, ports)

    @router.get("")
    async def link_options(
        who: Annotated[CalendarAccess, Depends(access)],
        type: Annotated[str, Query(description="room, meeting, task, order…")],
    ) -> LinkOptionsOut:
        """Up to fifty recent choices; an unknown type is 422."""
        choices = await options.list(
            who.home, who.viewer, who.account_id, who.account_kind, type
        )
        return LinkOptionsOut(items=[_out(choice) for choice in choices])

    return router
