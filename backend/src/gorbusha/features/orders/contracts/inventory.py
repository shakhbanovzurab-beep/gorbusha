"""What the store's inventory may read of its delivered orders (G11.1).

The inventory slice never touches the orders tables: it asks this port for the lines of
the store's delivered orders in the transaction it opened. A line carries the product id,
the SKU, the name, the supplier, the quantity and the price the store paid.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class PurchaseLine:
    """One delivered order line as the store's inventory sees it."""

    product_id: UUID
    sku: str | None
    name: str
    supplier_name: str
    quantity: int
    price: Decimal
    delivered_at: datetime


class StorePurchases(Protocol):
    """The delivered lines of one store's orders."""

    async def delivered_lines(
        self, session: AsyncSession, store_org_id: UUID
    ) -> tuple[PurchaseLine, ...]:
        """Every line of the store's delivered orders, oldest delivery first."""
        ...


STORE_PURCHASES: PortKey[StorePurchases] = PortKey("orders.store_purchases")
