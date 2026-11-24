"""The calendar slice as composition sees it (G8.5)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from gorbusha.core.account_data.handlers import ACCOUNT_DATA_HANDLERS
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.features.calendar.application.account_data import ACCOUNT_DATA, CalendarAccountData
from gorbusha.features.calendar.application.events import CalendarEvents
from gorbusha.features.calendar.channels.agent_tools import CALENDAR_TOOLS, calendar_tools
from gorbusha.features.calendar.channels.http.events import build_calendar_router
from gorbusha.features.calendar.contracts import CALENDAR_EVENTS
from gorbusha.features.calendar.infrastructure.records import CALENDAR_MODELS


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """The account's calendar over the shared transactions and outbox."""
    events = CalendarEvents(services.transactions, services.outbox)
    yield FeatureParts(
        http_routers=(build_calendar_router(events, services.transactions, services.ports),),
        agent_tools=calendar_tools(services.transactions, services.outbox),
        provides=(ACCOUNT_DATA_HANDLERS.bind(CalendarAccountData(services.transactions)),),
    )


CALENDAR: Final = FeatureModule(
    name="calendar",
    build=build,
    models=CALENDAR_MODELS,
    events=CALENDAR_EVENTS,
    account_data=(ACCOUNT_DATA,),
    agent_tools=CALENDAR_TOOLS,
)
