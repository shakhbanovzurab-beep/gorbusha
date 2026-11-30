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

    async def list(  # noqa: PLR0911 — one branch per link type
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
            page = await self._ports.get(OPEN_ORDERS).list(
                home, account_id, account_kind.value, OpenOrderFilter(limit=LIMIT)
            )
            return tuple(
                LinkChoice(order.id, f"Заказ №{order.number}", order.status)
                for order in page.items
            )
        if linked_type == "supplier":
            suppliers, _ = await self._ports.get(OPEN_CATALOG).suppliers(home, limit=LIMIT)
            return tuple(
                LinkChoice(supplier.id, supplier.name, supplier.city)
                for supplier in suppliers
            )
        async with self._transactions.begin(
            TenancyScope(home, viewer.user_id, account_id), read_only=True
        ) as session:
            if linked_type == "event":
                rows = await session.scalars(
                    select(Event)
                    .where(Event.account_id == account_id)
                    .order_by(Event.starts_at.desc(), Event.id.desc())
                    .limit(LIMIT)
                )
                return tuple(
                    LinkChoice(row.id, row.title, row.starts_at.isoformat()) for row in rows
                )
            if linked_type in {"meeting", "note"}:
                meetings = await self._ports.get(MEETING_READER).recent(
                    session, viewer, LIMIT
                )
                return tuple(
                    LinkChoice(item.meeting_id, item.title, item.started_at.isoformat())
                    for item in meetings
                )
            if linked_type == "task":
                tasks = await self._ports.get(TASK_READER).recent(session, viewer, LIMIT)
                return tuple(
                    LinkChoice(
                        item.task_id,
                        item.title,
                        item.due_on.isoformat() if item.due_on else item.status.value,
                    )
                    for item in tasks
                )
            if linked_type == "store":
                stores = await self._ports.get(STORE_DIRECTORY_READER).public_stores(
                    session
                )
                return tuple(
                    LinkChoice(store.org_id, store.name, store.city)
                    for store in stores[:LIMIT]
                )
            if linked_type == "user":
                return await self._people(session, account_id)
        return ()

    async def _people(
        self, session: AsyncSession, account_id: UUID
    ) -> tuple[LinkChoice, ...]:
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
