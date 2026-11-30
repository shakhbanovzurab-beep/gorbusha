"""Choices for an event's platform link, as the form lists them instead of ids."""

from dataclasses import dataclass
from http import HTTPStatus
from typing import Final
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.calendar.application.links import LINK_TYPES
from gorbusha.features.calendar.infrastructure.records import Event
from gorbusha.features.catalog.contracts.open import OPEN_CATALOG
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER
from gorbusha.features.notes.contracts import MEETING_READER
from gorbusha.features.orders.contracts.open import OPEN_ORDERS, OpenOrderFilter
from gorbusha.features.tasks.contracts import TASK_READER
from gorbusha.features.workspaces.contracts import (
    ACCOUNT_READER,
    STORE_DIRECTORY_READER,
    AccountKind,
    Viewer,
)

LIMIT: Final = 50


@dataclass(frozen=True, slots=True)
class LinkChoice:
    """One object a person may link: its id, the name they read and a hint."""

    id: UUID
    title: str
    subtitle: str | None


class CalendarLinkOptions:
    """Lists what an event's link may point at, under the viewer's access."""

    def __init__(self, transactions: HomeTransactions, ports: PortDirectory) -> None:
        self._transactions = transactions
        self._ports = ports

    async def list(
        self,
        home: Home,
        viewer: Viewer,
        account_id: UUID,
        account_kind: AccountKind,
        linked_type: str,
    ) -> tuple[LinkChoice, ...]:
        """Up to fifty recent choices of the type, or none for a new room."""
        if linked_type not in LINK_TYPES:
            raise AppError("calendar_link_type_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        if linked_type == "room":
            return ()
        if linked_type == "order":
            return await self._orders(home, account_id, account_kind)
        if linked_type == "supplier":
            return await self._suppliers(home)
        async with self._transactions.begin(
            TenancyScope(home, viewer.user_id, account_id), read_only=True
        ) as session:
            handlers = {
                "event": self._events,
                "meeting": self._meetings,
                "note": self._meetings,
                "task": self._tasks,
                "store": self._stores,
                "user": self._people,
            }
            handler = handlers.get(linked_type)
            return () if handler is None else await handler(session, viewer, account_id)

    async def _orders(
        self, home: Home, account_id: UUID, account_kind: AccountKind
    ) -> tuple[LinkChoice, ...]:
        page = await self._ports.get(OPEN_ORDERS).list(
            home, account_id, account_kind.value, OpenOrderFilter(limit=LIMIT)
        )
        return tuple(
            LinkChoice(order.id, f"Заказ №{order.number}", order.status) for order in page.items
        )

    async def _suppliers(self, home: Home) -> tuple[LinkChoice, ...]:
        suppliers, _ = await self._ports.get(OPEN_CATALOG).suppliers(home, limit=LIMIT)
        return tuple(
            LinkChoice(supplier.id, supplier.name, supplier.city) for supplier in suppliers
        )

    async def _events(
        self, session: AsyncSession, viewer: Viewer, account_id: UUID
    ) -> tuple[LinkChoice, ...]:
        del viewer
        rows = await session.scalars(
            select(Event)
            .where(Event.account_id == account_id)
            .order_by(Event.starts_at.desc(), Event.id.desc())
            .limit(LIMIT)
        )
        return tuple(LinkChoice(row.id, row.title, row.starts_at.isoformat()) for row in rows)

    async def _meetings(
        self, session: AsyncSession, viewer: Viewer, account_id: UUID
    ) -> tuple[LinkChoice, ...]:
        del account_id
        meetings = await self._ports.get(MEETING_READER).recent(session, viewer, LIMIT)
        return tuple(
            LinkChoice(item.meeting_id, item.title, item.started_at.isoformat())
            for item in meetings
        )

    async def _tasks(
        self, session: AsyncSession, viewer: Viewer, account_id: UUID
    ) -> tuple[LinkChoice, ...]:
        del account_id
        tasks = await self._ports.get(TASK_READER).recent(session, viewer, LIMIT)
        return tuple(
            LinkChoice(
                item.task_id,
                item.title,
                item.due_on.isoformat() if item.due_on else item.status.value,
            )
            for item in tasks
        )

    async def _stores(
        self, session: AsyncSession, viewer: Viewer, account_id: UUID
    ) -> tuple[LinkChoice, ...]:
        del viewer, account_id
        stores = await self._ports.get(STORE_DIRECTORY_READER).public_stores(session)
        return tuple(LinkChoice(store.org_id, store.name, store.city) for store in stores[:LIMIT])

    async def _people(
        self, session: AsyncSession, viewer: Viewer, account_id: UUID
    ) -> tuple[LinkChoice, ...]:
        del viewer
        members = await self._ports.get(ACCOUNT_READER).members(session, account_id)
        names = await self._ports.get(ACCOUNT_PROFILE_READER).names(
            session, [member.user_id for member in members]
        )
        return tuple(
            LinkChoice(
                member.user_id,
                names.get(member.user_id, ""),
                member.job_title.value,
            )
            for member in members[:LIMIT]
        )
