"""The `CALENDARS` binding: each call through the connection's provider session, to the
calendar adapter of the connection's app (plan §3.3). Providers bring their adapters with
their steps — Google Calendar (step 10), Outlook (13), CalDAV and Yandex (16)."""

from collections.abc import Mapping
from datetime import datetime
from typing import Protocol
from uuid import UUID

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.connectors.application.capability_sessions import CapabilitySessions
from gorbusha.features.connectors.application.provider_access import ConnectorProviderAccess
from gorbusha.features.connectors.contracts.calendar_errors import (
    CalendarUnsupportedError,
)
from gorbusha.features.connectors.contracts.calendars import (
    CalendarNotification,
    ChangesQuery,
    EventChanges,
    EventPage,
    EventTarget,
    EventWrite,
    RemoteCalendar,
    RemoteEvent,
    WatchChannel,
    WatchRequest,
    WindowQuery,
)
from gorbusha.features.connectors.contracts.provider import ProviderSession
from gorbusha.features.connectors.domain.catalogue import App


class CalendarAdapter(Protocol):
    """One provider's calendar API over an authorized session."""

    async def calendars(self, session: ProviderSession) -> tuple[RemoteCalendar, ...]:
        """The account's calendars."""
        ...

    async def window(self, session: ProviderSession, query: WindowQuery) -> EventPage:
        """Occurrences in a window."""
        ...

    async def changes(self, session: ProviderSession, query: ChangesQuery) -> EventChanges:
        """One page of a sync pass."""
        ...

    async def write(self, session: ProviderSession, write: EventWrite) -> RemoteEvent:
        """Create or change an event."""
        ...

    async def delete(self, session: ProviderSession, target: EventTarget) -> None:
        """Delete an event."""
        ...

    async def watch(self, session: ProviderSession, request: WatchRequest) -> WatchChannel:
        """Open a push channel."""
        ...

    async def renew(
        self, session: ProviderSession, channel: WatchChannel, until: datetime
    ) -> WatchChannel | None:
        """Extend a push channel, or None."""
        ...

    async def stop(self, session: ProviderSession, channel: WatchChannel) -> None:
        """Close a push channel."""
        ...

    def notifications(
        self, headers: Mapping[str, str], body: bytes
    ) -> tuple[CalendarNotification, ...]:
        """A push call's notifications."""
        ...


class ConnectorCalendars:
    """Calendars of every provider behind one port."""

    def __init__(
        self, access: ConnectorProviderAccess, adapters: Mapping[App, CalendarAdapter]
    ) -> None:
        self._sessions = CapabilitySessions(access, adapters, CalendarUnsupportedError)

    async def calendars(
        self, scope: TenancyScope, connection_id: UUID
    ) -> tuple[RemoteCalendar, ...]:
        """The account's calendars."""
        return await self._sessions.run(scope, connection_id, lambda a, s: a.calendars(s))

    async def window(
        self, scope: TenancyScope, connection_id: UUID, query: WindowQuery
    ) -> EventPage:
        """Occurrences of one calendar in a window."""
        return await self._sessions.run(scope, connection_id, lambda a, s: a.window(s, query))

    async def changes(
        self, scope: TenancyScope, connection_id: UUID, query: ChangesQuery
    ) -> EventChanges:
        """One page of a sync pass."""
        return await self._sessions.run(scope, connection_id, lambda a, s: a.changes(s, query))

    async def write(
        self, scope: TenancyScope, connection_id: UUID, write: EventWrite
    ) -> RemoteEvent:
        """Create an event, or change one whose etag is current."""
        return await self._sessions.run(scope, connection_id, lambda a, s: a.write(s, write))

    async def delete(self, scope: TenancyScope, connection_id: UUID, target: EventTarget) -> None:
        """Delete an event."""
        await self._sessions.run(scope, connection_id, lambda a, s: a.delete(s, target))

    async def watch(
        self, scope: TenancyScope, connection_id: UUID, request: WatchRequest
    ) -> WatchChannel:
        """Open a push channel on one calendar."""
        return await self._sessions.run(scope, connection_id, lambda a, s: a.watch(s, request))

    async def renew(
        self, scope: TenancyScope, connection_id: UUID, channel: WatchChannel, until: datetime
    ) -> WatchChannel | None:
        """Extend a push channel, or None where the provider cannot."""
        return await self._sessions.run(
            scope, connection_id, lambda a, s: a.renew(s, channel, until)
        )

    async def stop(self, scope: TenancyScope, connection_id: UUID, channel: WatchChannel) -> None:
        """Close a push channel."""
        await self._sessions.run(scope, connection_id, lambda a, s: a.stop(s, channel))

    def notifications(
        self, app: str, headers: Mapping[str, str], body: bytes
    ) -> tuple[CalendarNotification, ...]:
        """A push call's notifications; none for an app without calendars or a stray call."""
        adapter = self._sessions.adapter(app)
        return () if adapter is None else adapter.notifications(headers, body)
