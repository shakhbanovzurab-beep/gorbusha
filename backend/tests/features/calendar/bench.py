"""The calendar's service over the ports a test needs."""

import uuid
from collections.abc import Collection, Mapping
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.agent_tools.events import ActionItemExecuted
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.ports.keys import PortBinding
from gorbusha.features.calendar.application.events import CalendarEvents
from gorbusha.features.calendar.contracts import CALENDAR_EVENTS
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER, AccountProfile
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.harness.database_access import DatabaseAccess

CALENDAR_OUTBOX = EventOutbox(EventTypes((*CALENDAR_EVENTS, ActionItemExecuted)))


class NoProfiles:
    """People without a profile: a calendar falls back to UTC."""

    async def profile(self, session: AsyncSession, user_id: uuid.UUID) -> AccountProfile | None:
        del session, user_id
        return None

    async def names(
        self, session: AsyncSession, user_ids: Collection[uuid.UUID]
    ) -> Mapping[uuid.UUID, str]:
        del session, user_ids
        return {}


def calendar_events(db: DatabaseAccess, *bindings: PortBinding[Any]) -> CalendarEvents:
    """The events over real accounts, people without a profile and the test's own ports."""
    ports = PortDirectory()
    ports.install(
        [
            ACCOUNT_PROFILE_READER.bind(NoProfiles()),
            ACCOUNT_READER.bind(AccountDirectory()),
            *bindings,
        ]
    )
    return CalendarEvents(db.transactions, CALENDAR_OUTBOX, ports)
