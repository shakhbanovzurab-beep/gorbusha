"""What analytics may read of the catalogue (G6.1)."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class SupplierCatalogSnapshot:
    """One supplier's live catalogue and when its prices were last parsed.

    `products` counts positions, as the supplier's own screen lists them: a model offered from
    three countries is three lines, each with its own price and stock.
    """

    products: int
    in_stock: int
    out_of_stock: int
    no_stock: int
    categories: tuple[tuple[str, int], ...]
    last_import_at: datetime | None


@dataclass(frozen=True, slots=True)
class MarketSnapshot:
    """The market every store sees: products, suppliers, stock and categories."""

    products: int
    suppliers: int
    in_stock: int
    out_of_stock: int
    no_stock: int
    offers: int
    in_stock_offers: int
    average_price: Decimal
    categories: tuple[tuple[str, int], ...]


class CatalogAnalytics(Protocol):
    """Reads listings, products and price lists for a daily projection."""

    async def supplier_snapshots(
        self, session: AsyncSession, account_ids: Collection[UUID]
    ) -> Mapping[UUID, SupplierCatalogSnapshot]:
        """Each supplier's catalogue, or no entry for one without offers."""
        ...

    async def supplier_ids_changed(
        self, session: AsyncSession, start: datetime, end: datetime
    ) -> tuple[UUID, ...]:
        """Suppliers whose listings or price lists changed in the window."""
        ...

    async def product_categories(
        self, session: AsyncSession, product_ids: Collection[UUID]
    ) -> Mapping[UUID, str]:
        """The category of each product id."""
        ...

    async def product_brands(
        self, session: AsyncSession, product_ids: Collection[UUID]
    ) -> Mapping[UUID, str]:
        """The brand of each product id."""
        ...

    async def brands_for_skus(
        self, session: AsyncSession, skus: Collection[str]
    ) -> Mapping[str, str]:
        """The brand each SKU belongs to, where a catalogue offer names it."""
        ...

    async def market_snapshot(self, session: AsyncSession) -> MarketSnapshot:
        """Every active supplier's listings, as a store reads the market."""
        ...

    async def supplier_product_counts(
        self, session: AsyncSession, account_ids: Collection[UUID]
    ) -> Mapping[UUID, int]:
        """How many listings each supplier offers."""
        ...


CATALOG_ANALYTICS: PortKey[CatalogAnalytics] = PortKey("catalog.analytics")
