"""What inventory tells other slices when a store product's price changes."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class ProductPriceChange:
    """The SKU and effective prices of a store product after an edit."""

    sku: str
    purchase_price: Decimal
    retail_price: Decimal


class ProductPriceListener(Protocol):
    """A slice that updates its open orders and sales after a store price edit."""

    async def product_prices_changed(
        self, org_id: UUID, changes: tuple[ProductPriceChange, ...]
    ) -> None:
        """Apply the new prices to pending orders and their sales."""
        ...


STORE_PRICE_LISTENER: PortKey[ProductPriceListener] = PortKey("inventory.price_listener")
