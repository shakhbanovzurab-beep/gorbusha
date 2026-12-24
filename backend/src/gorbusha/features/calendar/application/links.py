"""Calendar links to real platform objects: type and id, checked under the viewer's access."""

from dataclasses import dataclass
from http import HTTPStatus
from typing import Final
from urllib.parse import quote
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.calendar.infrastructure.records import Event
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER
from gorbusha.features.meetings.contracts import ROOM_LINKS, RoomNotFoundError, RoomState
from gorbusha.features.notes.contracts import MEETING_READER
from gorbusha.features.orders.contracts.open import OPEN_ORDERS
from gorbusha.features.tasks.contracts import TASK_READER
from gorbusha.features.workspaces.contracts import (
    ACCOUNT_READER,
    PUBLIC_ACCOUNT_READER,
    AccountKind,
    AccountStatus,
    Viewer,
)

LINK_TYPES: Final = frozenset(
    {"room", "meeting", "task", "order", "supplier", "store", "user", "note", "event"}
)


@dataclass(frozen=True, slots=True)
class LinkFacts:
    """What an event points at, with the title a person reads and where it opens."""

    type: str
    id: UUID
    title: str
    url: str


@dataclass(frozen=True, slots=True)
class LinkTarget:
    """The platform object an event names; a room belongs to the event's author."""

    type: str
    id: UUID
    room_owner_id: UUID


@dataclass(frozen=True, slots=True)
class _LinkQuery:
    """One link resolution: the viewer's space and the object the event names."""

    session: AsyncSession
    viewer: Viewer
    account_id: UUID
    account_kind: AccountKind
    linked_type: str
    linked_id: UUID
    room_owner_id: UUID

    @property
    def portal(self) -> str:
        return "store" if self.account_kind is AccountKind.STORE else "app"


class CalendarLinks:
    """Resolves and checks a calendar event's platform link."""

    def __init__(self, ports: PortDirectory) -> None:
        self._ports = ports

    async def required(
        self, session: AsyncSession, viewer: Viewer, target: LinkTarget
    ) -> LinkFacts:
        """The link's title and route; an unknown type or a missing object is refused."""
        if target.type not in LINK_TYPES:
            raise AppError("calendar_link_type_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        found = await self.find(session, viewer, target)
        if found is None:
            raise AppError("calendar_link_not_found", HTTPStatus.NOT_FOUND)
        return found

    async def find(
        self, session: AsyncSession, viewer: Viewer, target: LinkTarget
    ) -> LinkFacts | None:
        """The link's title and route, or none when the viewer cannot open the object."""
        account_id = viewer.account_id
        if account_id is None:
            raise AppError("calendar_account_not_found", HTTPStatus.NOT_FOUND)
        account = await self._ports.get(ACCOUNT_READER).account(session, account_id)
        if account is None:
            raise AppError("calendar_account_not_found", HTTPStatus.NOT_FOUND)
        resolver = {
            "room": self._found_room,
            "meeting": self._found_meeting,
            "note": self._found_meeting,
            "task": self._found_task,
            "order": self._found_order,
            "supplier": self._found_account,
            "store": self._found_account,
            "user": self._found_user,
            "event": self._found_event,
        }.get(target.type)
        if resolver is None:
            return None
        return await resolver(
            _LinkQuery(
                session,
                viewer,
                account_id,
                account.kind,
                target.type,
                target.id,
                target.room_owner_id,
            )
        )

    async def open_room(self, session: AsyncSession, row: Event, owner_id: UUID) -> LinkFacts:
        """The event's new video room, made once and kept by its id."""
        room = await self._ports.get(ROOM_LINKS).open_for_event(
            session, owner_id, row.account_id, str(row.id), row.title
        )
        row.linked_type, row.linked_id = "room", room.room_id
        return LinkFacts("room", room.room_id, row.title, room.url)

    async def rename_room(self, session: AsyncSession, row: Event) -> None:
        """The event's room, if it has one, named as the event is now."""
        if row.linked_type == "room" and row.linked_id is not None:
            rooms = self._ports.get(ROOM_LINKS)
            await rooms.rename(session, row.created_by, row.linked_id, row.title)

    async def room_ended(self, session: AsyncSession, row: Event) -> bool:
        """Whether the event's room is closed: its link no longer lets anyone in."""
        if row.linked_type != "room" or row.linked_id is None:
            return False
        room = await self._ports.get(ROOM_LINKS).link(session, row.created_by, row.linked_id)
        return room.state is RoomState.CLOSED

    async def _found_room(self, query: _LinkQuery) -> LinkFacts | None:
        try:
            room = await self._ports.get(ROOM_LINKS).link(
                query.session, query.room_owner_id, query.linked_id
            )
        except RoomNotFoundError:
            return None
        return LinkFacts("room", query.linked_id, "", room.url)

    async def _found_meeting(self, query: _LinkQuery) -> LinkFacts | None:
        meetings = await self._ports.get(MEETING_READER).facts(
            query.session, query.viewer, [query.linked_id]
        )
        meeting = meetings.get(query.linked_id)
        if meeting is None:
            return None
        return LinkFacts(
            "meeting",
            query.linked_id,
            meeting.title,
            f"/{query.portal}/meetings/notes/{query.linked_id}",
        )

    async def _found_task(self, query: _LinkQuery) -> LinkFacts | None:
        tasks = await self._ports.get(TASK_READER).facts(
            query.session, query.viewer, [query.linked_id]
        )
        task = tasks.get(query.linked_id)
        if task is None:
            return None
        return LinkFacts(
            "task", query.linked_id, task.title, f"/{query.portal}/kanban?task={query.linked_id}"
        )

    async def _found_order(self, query: _LinkQuery) -> LinkFacts | None:
        order = await self._ports.get(OPEN_ORDERS).get(
            query.session, query.account_id, query.account_kind.value, query.linked_id
        )
        if order is None:
            return None
        return LinkFacts(
            "order",
            query.linked_id,
            f"Заказ №{order.number}",
            f"/{query.portal}/orders?order={query.linked_id}",
        )

    async def _found_account(self, query: _LinkQuery) -> LinkFacts | None:
        account = await self._ports.get(PUBLIC_ACCOUNT_READER).public_account(
            query.session, query.linked_id
        )
        expected = AccountKind.SUPPLIER if query.linked_type == "supplier" else AccountKind.STORE
        if account is None or account.kind is not expected:
            return None
        page = "/app/stores" if query.linked_type == "store" else "/store/suppliers"
        return LinkFacts(
            query.linked_type, query.linked_id, account.name, f"{page}?q={quote(account.name)}"
        )

    async def _found_user(self, query: _LinkQuery) -> LinkFacts | None:
        profile = await self._ports.get(ACCOUNT_PROFILE_READER).profile(
            query.session, query.linked_id
        )
        memberships = (
            ()
            if profile is None
            else await self._ports.get(ACCOUNT_READER).memberships(query.session, query.linked_id)
        )
        if profile is None or not any(
            membership.org_id == query.account_id and membership.status is AccountStatus.ACTIVE
            for membership in memberships
        ):
            return None
        names = await self._ports.get(ACCOUNT_PROFILE_READER).names(
            query.session, [query.linked_id]
        )
        return LinkFacts(
            "user",
            query.linked_id,
            names.get(query.linked_id, "Участник"),
            f"/{query.portal}/messages?user={query.linked_id}",
        )

    async def _found_event(self, query: _LinkQuery) -> LinkFacts | None:
        row = await query.session.scalar(
            select(Event).where(Event.id == query.linked_id, Event.account_id == query.account_id)
        )
        if row is None:
            return None
        return LinkFacts(
            "event",
            query.linked_id,
            row.title,
            f"/{query.portal}/calendar?event={query.linked_id}",
        )
