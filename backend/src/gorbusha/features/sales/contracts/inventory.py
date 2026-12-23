"""What the store's inventory may read of its paid consumer sales (G11.1).

A sale line carries the SKU the external channel sent. The inventory subtracts the sold
quantity from the matching store product; a sale without a SKU changes no stock. SKUs are the
same whatever their case, so both readings answer once per SKU, in lower case.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class SoldLine:
    """The paid quantity of one SKU in one store."""

    sku: str
    quantity: int


@dataclass(frozen=True, slots=True)
class SoldPace:
    """How one SKU sells: units paid for since a moment, and when it last sold at all."""

    sku: str
    recent: int
    last_sold_at: datetime


@dataclass(frozen=True, slots=True)
class PendingLine:
    """The units of one SKU buyers asked for and have not paid yet, by their latest name."""

    sku: str
    name: str
    quantity: int


@dataclass(frozen=True, slots=True)
class SoldName:
    """The latest name a SKU was sold under."""

    sku: str
    name: str


class StoreSales(Protocol):
    """The paid sale lines of one store."""

    async def sold_lines(self, session: AsyncSession, store_org_id: UUID) -> tuple[SoldLine, ...]:
        """Paid quantities by SKU, sorted by SKU."""
        ...

    async def pace(
        self, session: AsyncSession, store_org_id: UUID, since: datetime
    ) -> tuple[SoldPace, ...]:
        """How every SKU the store ever sold has been selling since the moment."""
        ...

    async def pending_lines(
        self, session: AsyncSession, store_org_id: UUID
    ) -> tuple[PendingLine, ...]:
        """The units of the sales that wait for payment, by SKU."""
        ...

    async def names(
        self, session: AsyncSession, store_org_id: UUID, skus: tuple[str, ...]
    ) -> tuple[SoldName, ...]:
        """The names of these lower-case SKUs in the store's sales."""
        ...


STORE_SALES: PortKey[StoreSales] = PortKey("sales.store_sales")
