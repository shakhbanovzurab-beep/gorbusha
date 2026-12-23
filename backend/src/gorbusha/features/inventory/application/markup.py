"""The store's global markup over purchase prices (G11.2)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from http import HTTPStatus
from uuid import UUID

from gorbusha.core.db.trade_lock import lock_account_trade
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.markup_row import read_markup
from gorbusha.features.inventory.application.price_changes import announce_prices
from gorbusha.features.inventory.domain.markup import MarkupKind
from gorbusha.features.inventory.infrastructure.records import StoreMarkup as StoreMarkupRecord


@dataclass(frozen=True, slots=True)
class MarkupFacts:
    """The store's markup as the API returns it."""

    kind: str
    value: Decimal


class StoreMarkups:
    """Reads and writes the markup every good without a retail price of its own follows."""

    def __init__(self, transactions: Transactions, ports: PortDirectory) -> None:
        self._transactions = transactions
        self._ports = ports

    async def get(self, org_id: UUID) -> MarkupFacts:
        """The store's markup; a store without a row has no markup yet."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            found = await read_markup(session, org_id)
        if found is None:
            return MarkupFacts(MarkupKind.PERCENT.value, Decimal("0"))
        return MarkupFacts(found.kind.value, found.value)

    async def set(self, org_id: UUID, kind: str, value: Decimal) -> MarkupFacts:
        """Set the store's markup and bring the sales awaiting payment to the prices it gives.

        The Telegram showcase and the cabinet read the same value, so both change at once.
        """
        try:
            parsed = MarkupKind(kind)
        except ValueError as error:
            raise AppError("store_markup_kind_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
        if value < 0:
            raise AppError("store_markup_value_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await lock_account_trade(session, org_id)
            row = await session.get(StoreMarkupRecord, org_id, with_for_update=True)
            if row is None:
                row = StoreMarkupRecord(
                    org_id=org_id, kind=parsed.value, value=value, updated_at=now
                )
                session.add(row)
            else:
                row.kind, row.value, row.updated_at = parsed.value, value, now
            await announce_prices(session, self._ports, org_id)
        return MarkupFacts(parsed.value, value)
