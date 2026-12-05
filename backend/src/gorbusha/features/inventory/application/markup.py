"""The store's global markup over purchase prices (G11.2)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from http import HTTPStatus
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.inventory.domain.products import MarkupKind, StoreMarkup
from gorbusha.features.inventory.infrastructure.records import StoreMarkup as StoreMarkupRecord


@dataclass(frozen=True, slots=True)
class MarkupFacts:
    """The store's markup as the API returns it."""

    kind: str
    value: Decimal


async def read_markup(session: AsyncSession, org_id: UUID) -> StoreMarkup | None:
    """The store's markup row as the domain sees it, or None before the first change."""
    row = await session.get(StoreMarkupRecord, org_id)
    if row is None:
        return None
    return StoreMarkup(MarkupKind(row.kind), row.value)


class StoreMarkups:
    """Reads and writes the store's markup; every bought good without a retail price follows it."""

    def __init__(self, transactions: HomeTransactions) -> None:
        self._transactions = transactions

    async def get(self, home: Home, org_id: UUID) -> MarkupFacts:
        """The store's markup; a store without a row has no markup yet."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            found = await read_markup(session, org_id)
        if found is None:
            return MarkupFacts(MarkupKind.PERCENT.value, Decimal("0"))
        return MarkupFacts(found.kind.value, found.value)

    async def set(self, home: Home, org_id: UUID, kind: str, value: Decimal) -> MarkupFacts:
        """Set the store's markup; the Telegram showcase and the cabinet read the same value."""
        try:
            parsed = MarkupKind(kind)
        except ValueError as error:
            raise AppError("store_markup_kind_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
        if value < 0:
            raise AppError("store_markup_value_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            row = await session.get(StoreMarkupRecord, org_id, with_for_update=True)
            if row is None:
                row = StoreMarkupRecord(
                    org_id=org_id, kind=parsed.value, value=value, updated_at=now
                )
                session.add(row)
            else:
                row.kind, row.value, row.updated_at = parsed.value, value, now
            await session.flush()
        return MarkupFacts(parsed.value, value)
