"""What the store's inventory may read of its paid consumer sales (G11.1).

A sale line carries the SKU the external channel sent. The inventory subtracts the sold
quantity from the matching store product; a sale without a SKU changes no stock.
"""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class SoldLine:
    """The paid quantity of one SKU in one store."""

    sku: str
    quantity: int


class StoreSales(Protocol):
    """The paid sale lines of one store."""

    async def sold_lines(self, session: AsyncSession, store_org_id: UUID) -> tuple[SoldLine, ...]:
        """Paid quantities by SKU, sorted by SKU."""
        ...


STORE_SALES: PortKey[StoreSales] = PortKey("sales.store_sales")
