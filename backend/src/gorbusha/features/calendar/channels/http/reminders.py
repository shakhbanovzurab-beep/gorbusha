"""The cabinet's pending calendar reminders (`/v1/calendar/reminders`, G8.5 upgrade)."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.calendar.application.reminders import CalendarReminders, ReminderFacts
from gorbusha.features.calendar.channels.http.access import CalendarAccess, require_calendar


class ReminderOut(BaseModel):
    """One reminder whose moment has come, with the event it belongs to."""

    id: UUID
    event_id: UUID
    title: str
    starts_at: datetime
    minutes_before: int
    due_at: datetime


def _out(facts: ReminderFacts) -> ReminderOut:
    return ReminderOut(
        id=facts.id,
        event_id=facts.event_id,
        title=facts.title,
        starts_at=facts.starts_at,
        minutes_before=facts.minutes_before,
        due_at=facts.due_at,
    )


def build_reminders_router(
    reminders: CalendarReminders, transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    """Read what is due and acknowledge what the cabinet showed."""
    router = APIRouter(prefix="/v1/calendar/reminders", tags=["calendar"])
    access = require_calendar(transactions, ports)

    @router.get("")
    async def pending_reminders(
        who: Annotated[CalendarAccess, Depends(access)],
    ) -> list[ReminderOut]:
        """Reminders due now and not yet shown, earliest first."""
        return [
            _out(item)
            for item in await reminders.pending(who.home, who.account_id)
        ]

    @router.post("/{delivery_id}/ack", status_code=204)
    async def acknowledge_reminder(
        who: Annotated[CalendarAccess, Depends(access)], delivery_id: UUID
    ) -> Response:
        """Mark a reminder as shown so it is not delivered again."""
        await reminders.acknowledge(who.home, who.account_id, delivery_id)
        return Response(status_code=204)

    return router
