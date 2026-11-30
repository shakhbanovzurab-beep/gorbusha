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
            return self._refuse(
                "calendar_link_not_found", HTTPStatus.NOT_FOUND, strict=strict
            )
        return found

    async def _found(  # noqa: C901, PLR0911, PLR0912, PLR0913, PLR0917 — one branch per link type
        self,
        session: AsyncSession,
        viewer: Viewer,
        account_id: UUID,
        account_kind: AccountKind,
        linked_type: str,
        linked_id: UUID,
        room_owner_id: UUID | None,
    ) -> LinkFacts | None:
        portal = "store" if account_kind is AccountKind.STORE else "app"
        if linked_type == "room":
            try:
                room = await self._ports.get(ROOM_LINKS).link(
                    session, room_owner_id or viewer.user_id, linked_id
                )
            except RoomNotFoundError:
                return None
            return LinkFacts("room", linked_id, "", room.url)
        if linked_type in {"meeting", "note"}:
            meetings = await self._ports.get(MEETING_READER).facts(
                session, viewer, [linked_id]
            )
            meeting = meetings.get(linked_id)
            if meeting is None:
                return None
            return LinkFacts(
                "meeting", linked_id, meeting.title, f"/{portal}/meetings/notes/{linked_id}"
            )
        if linked_type == "task":
            tasks = await self._ports.get(TASK_READER).facts(session, viewer, [linked_id])
            task = tasks.get(linked_id)
            if task is None:
                return None
            return LinkFacts(
                "task", linked_id, task.title, f"/{portal}/kanban?task={linked_id}"
            )
        if linked_type == "order":
            order = await self._ports.get(OPEN_ORDERS).get(
                session, account_id, account_kind.value, linked_id
            )
            if order is None:
                return None
            return LinkFacts(
                "order", linked_id, f"Заказ №{order.number}",
                f"/{portal}/orders?order={linked_id}",
            )
        if linked_type in {"supplier", "store"}:
            account = await self._ports.get(PUBLIC_ACCOUNT_READER).public_account(
                session, linked_id
            )
            expected = AccountKind.SUPPLIER if linked_type == "supplier" else AccountKind.STORE
            if account is None or account.kind is not expected:
                return None
            page = "/app/stores" if linked_type == "store" else "/app/products?tab=sources"
            return LinkFacts(
                linked_type, linked_id, account.name, f"{page}&{linked_type}={linked_id}"
            )
        if linked_type == "user":
            profile = await self._ports.get(ACCOUNT_PROFILE_READER).profile(session, linked_id)
            memberships = (
                () if profile is None else await self._ports.get(ACCOUNT_READER).memberships(
                    session, linked_id
                )
            )
            if profile is None or not any(
                membership.org_id == account_id and membership.status is AccountStatus.ACTIVE
                for membership in memberships
            ):
                return None
            names = await self._ports.get(ACCOUNT_PROFILE_READER).names(session, [linked_id])
            return LinkFacts(
                "user",
                linked_id,
                names.get(linked_id, "Участник"),
                f"/{portal}/messages?user={linked_id}",
            )
        row = await session.scalar(
            select(Event).where(Event.id == linked_id, Event.account_id == account_id)
        )
        if row is None:
            return None
        return LinkFacts(
            "event", linked_id, row.title, f"/{portal}/calendar?event={linked_id}"
        )

    @staticmethod
    def _refuse(code: str, status: HTTPStatus, *, strict: bool) -> None:
        if strict:
            raise AppError(code, status)
