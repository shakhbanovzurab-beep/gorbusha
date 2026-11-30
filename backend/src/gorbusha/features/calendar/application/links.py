"""Calendar links to real platform objects: type and id, checked under the viewer's access."""

from dataclasses import dataclass
from http import HTTPStatus
from typing import Final
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.calendar.infrastructure.records import Event
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER
from gorbusha.features.meetings.contracts import ROOM_LINKS, RoomNotFoundError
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
class _LinkQuery:
    """One link resolution: the viewer's space and the object the event names."""

    session: AsyncSession
    viewer: Viewer
    account_id: UUID
    account_kind: AccountKind
    linked_type: str
    linked_id: UUID
    room_owner_id: UUID | None

    @property
    def portal(self) -> str:
        return "store" if self.account_kind is AccountKind.STORE else "app"


class CalendarLinks:
    """Resolves and checks a calendar event's platform link."""

    def __init__(self, ports: PortDirectory) -> None:
        self._ports = ports

    async def resolve(  # noqa: PLR0913, PLR0917 — the event's link and the viewer's space
        self,
        session: AsyncSession,
        viewer: Viewer,
        account_id: UUID,
        account_kind: AccountKind,
        linked_type: str | None,
        linked_id: UUID | None,
        *,
        strict: bool,
        room_owner_id: UUID | None = None,
    ) -> LinkFacts | None:
        """The link's title and route, or None; `strict` raises for a missing/foreign one."""
        if linked_type is None or linked_id is None:
            return None
        if linked_type not in LINK_TYPES:
            return self._refuse(
                "calendar_link_type_invalid",
                HTTPStatus.UNPROCESSABLE_ENTITY,
                strict=strict,
            )
        found = await self._found(
            session,
            viewer,
            account_id,
            account_kind,
            linked_type,
            linked_id,
            room_owner_id,
        )
        if found is None:
            return self._refuse("calendar_link_not_found", HTTPStatus.NOT_FOUND, strict=strict)
        return found

    async def _found(  # noqa: PLR0913, PLR0917 — the viewer's link and space
        self,
        session: AsyncSession,
        viewer: Viewer,
        account_id: UUID,
        account_kind: AccountKind,
        linked_type: str,
        linked_id: UUID,
        room_owner_id: UUID | None,
    ) -> LinkFacts | None:
        query = _LinkQuery(
            session, viewer, account_id, account_kind, linked_type, linked_id, room_owner_id
        )
        resolvers = {
            "room": self._found_room,
            "meeting": self._found_meeting,
            "note": self._found_meeting,
            "task": self._found_task,
            "order": self._found_order,
            "supplier": self._found_account,
            "store": self._found_account,
            "user": self._found_user,
            "event": self._found_event,
        }
        resolver = resolvers.get(linked_type)
        return None if resolver is None else await resolver(query)

    async def _found_room(self, query: _LinkQuery) -> LinkFacts | None:
        try:
            room = await self._ports.get(ROOM_LINKS).link(
                query.session, query.room_owner_id or query.viewer.user_id, query.linked_id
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
        page = "/app/stores" if query.linked_type == "store" else "/app/products?tab=sources"
        return LinkFacts(
            query.linked_type,
            query.linked_id,
            account.name,
            f"{page}&{query.linked_type}={query.linked_id}",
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

    @staticmethod
    def _refuse(code: str, status: HTTPStatus, *, strict: bool) -> None:
        if strict:
            raise AppError(code, status)
