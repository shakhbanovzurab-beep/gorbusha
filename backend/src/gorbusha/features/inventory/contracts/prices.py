"""The store's current prices for a slice that writes a sale at them."""

from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import PortKey
from gorbusha.features.sales.contracts.prices import ProductPriceChange


class StorePrices(Protocol):
    """The store's effective retail prices as they stand in a transaction."""

    async def current(self, session: AsyncSession, org_id: UUID) -> tuple[ProductPriceChange, ...]:
        """Every priced good of the assortment, one per SKU."""
        ...


STORE_PRICES: PortKey[StorePrices] = PortKey("inventory.store_prices")
