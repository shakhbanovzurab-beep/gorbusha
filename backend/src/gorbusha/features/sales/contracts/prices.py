"""The store's prices as sales need them: read by whoever writes a sale, moved by their owner."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class ProductPriceChange:
    """The SKU and effective prices of a store product; an unknown purchase price is None."""

    sku: str
    purchase_price: Decimal | None
    retail_price: Decimal


def price_key(sku: str) -> str:
    """The key a price and a sale line meet by: SKUs are the same whatever their case."""
    return sku.strip().casefold()


class PendingSaleRepricer(Protocol):
    """Keeps unpaid sales at the store's current prices."""

    async def product_prices_changed(
        self, session: AsyncSession, org_id: UUID, changes: tuple[ProductPriceChange, ...]
    ) -> None:
        """Apply the prices to the store's pending sales in the caller's transaction.

        The caller holds the account's trade lock. A price already in effect changes nothing.
        """
        ...


class StorePrices(Protocol):
    """The store's effective retail prices as they stand in a transaction."""

    async def current(self, session: AsyncSession, org_id: UUID) -> tuple[ProductPriceChange, ...]:
        """Every priced good of the assortment, one per SKU."""
        ...


PENDING_SALE_PRICES: PortKey[PendingSaleRepricer] = PortKey("sales.pending_prices")
STORE_PRICES: PortKey[StorePrices] = PortKey("sales.store_prices")
