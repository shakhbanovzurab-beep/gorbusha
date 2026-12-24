"""The calendar slice as composition sees it (G8.5)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from gorbusha.core.account_data.handlers import ACCOUNT_DATA_HANDLERS
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.features.calendar.application.account_data import ACCOUNT_DATA, CalendarAccountData
from gorbusha.features.calendar.application.categories import CalendarCategories
from gorbusha.features.calendar.application.events import CalendarEvents
from gorbusha.features.calendar.application.link_options import CalendarLinkOptions
from gorbusha.features.calendar.application.pending_rooms import PendingRoomEvents
from gorbusha.features.calendar.application.reminders import CalendarReminders
from gorbusha.features.calendar.channels.agent_event_specs import CALENDAR_TOOLS
from gorbusha.features.calendar.channels.agent_tools import CalendarTools
from gorbusha.features.calendar.channels.http.categories import build_categories_router
from gorbusha.features.calendar.channels.http.events import build_calendar_router
from gorbusha.features.calendar.channels.http.links import build_links_router
from gorbusha.features.calendar.channels.http.reminders import build_reminders_router
from gorbusha.features.calendar.channels.tasks import PERIODIC_JOBS, task_handlers
from gorbusha.features.calendar.contracts import CALENDAR_EVENTS
from gorbusha.features.calendar.infrastructure.records import CALENDAR_MODELS
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER
from gorbusha.features.meetings.contracts import PENDING_EVENTS, ROOM_LINKS
from gorbusha.features.workspaces.contracts import ACCOUNT_READER


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """The account's calendar over the shared transactions and outbox."""
    events = CalendarEvents(services.transactions, services.outbox, services.ports)
    categories = CalendarCategories(services.transactions)
    reminders = CalendarReminders(services.transactions)
    options = CalendarLinkOptions(services.transactions, services.ports)
    tools = CalendarTools(
        events,
        services.transactions,
        ActionItems(services.effects, services.outbox),
    )
    yield FeatureParts(
        http_routers=(
            build_calendar_router(events, services.transactions, services.ports),
            build_categories_router(categories, services.transactions, services.ports),
            build_reminders_router(reminders, services.transactions, services.ports),
            build_links_router(options, services.transactions, services.ports),
        ),
        task_handlers=task_handlers(reminders),
        periodic_jobs=PERIODIC_JOBS,
        agent_tools=tools.bound(),
        provides=(
            ACCOUNT_DATA_HANDLERS.bind(CalendarAccountData(services.transactions)),
            PENDING_EVENTS.bind(PendingRoomEvents()),
        ),
    )


CALENDAR: Final = FeatureModule(
    name="calendar",
    build=build,
    models=CALENDAR_MODELS,
    events=CALENDAR_EVENTS,
    account_data=(ACCOUNT_DATA,),
    agent_tools=CALENDAR_TOOLS,
    requires=(ACCOUNT_READER, ACCOUNT_PROFILE_READER, ROOM_LINKS),
)
