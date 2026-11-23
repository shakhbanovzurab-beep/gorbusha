"""What another slice may ask the catalogue about a listing (G2.2)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class MarketQuote:
    """The sale price, stock and identity of one supplier's listing."""

    product_id: UUID
    supplier_org_id: UUID
    supplier_name: str
    supplier_city: str
    supplier_contact: str
    supplier_phone: str
    name: str
    sku: str | None
    price: Decimal
    purchase_price: Decimal
    available: int | None
    currency: str


class MarketStock(Protocol):
    """Reads a supplier's listings and holds or releases their stock."""

    async def quotes(
        self, home: Home, supplier_org_id: UUID, product_ids: Sequence[UUID]
    ) -> Mapping[UUID, MarketQuote]:
        """The listings of these products at this supplier; missing ids are absent."""
        ...

    async def reserve(self, home: Home, supplier_org_id: UUID, lines: Mapping[UUID, int]) -> None:
        """Hold stock for the sent order; a listing without enough stock refuses."""
        ...

    async def release(self, home: Home, supplier_org_id: UUID, lines: Mapping[UUID, int]) -> None:
        """Release a held reservation; a repeat changes nothing."""
        ...

    async def consume(self, home: Home, supplier_org_id: UUID, lines: Mapping[UUID, int]) -> None:
        """Turn a held reservation into a stock decrement on delivery."""
        ...


MARKET_STOCK: PortKey[MarketStock] = PortKey("catalog.market_stock")
