"""What the open API reads from the catalogue (G5.2)."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class OpenProductFilter:
    """The open catalogue's filters and keyset page."""

    query: str | None = None
    supplier_id: UUID | None = None
    category: str | None = None
    limit: int = 50
    cursor: str | None = None
    product_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class OpenProduct:
    product_id: UUID
    sku: str | None
    name: str
    brand: str
    price: Decimal
    currency: str
    stock: int | None
    supplier_id: UUID
    supplier_name: str
    updated_at: datetime
    category: str = ""
    country: str | None = None
    countries: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class OpenProductPage:
    items: tuple[OpenProduct, ...]
    next_cursor: str | None


@dataclass(frozen=True, slots=True)
class OpenCountryOffer:
    """One country's best offer of a product."""

    country: str
    price: Decimal
    currency: str
    stock: int | None
    sku: str | None


@dataclass(frozen=True, slots=True)
class OpenStock:
    sku: str | None
    stock: int | None
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class OpenPrice:
    sku: str | None
    price: Decimal
    supplier_id: UUID
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class OpenSupplier:
    id: UUID
    name: str
    city: str
    rating: Decimal | None
    delivery_days: int | None
    min_order: int | None


@dataclass(frozen=True, slots=True)
class OpenSku:
    """The identity a supplier's SKU resolves to for an open order."""

    product_id: UUID
    name: str
    price: Decimal
    currency: str


class OpenCatalog(Protocol):
    """The catalogue projections an external key may read."""

    async def products(
        self,
        home: Home,
        org_id: UUID,
        kind: str,
        filters: OpenProductFilter,
    ) -> OpenProductPage:
        """Products with the best offer, keyset paged."""
        ...

    async def categories(self, home: Home, org_id: UUID) -> tuple[str, ...]:
        """The supplier's distinct product categories, for a storefront menu."""
        ...

    async def stock(
        self, home: Home, org_id: UUID, kind: str, skus: tuple[str, ...]
    ) -> tuple[OpenStock, ...]:
        """The stock of the requested SKUs."""
        ...

    async def prices(
        self, home: Home, org_id: UUID, kind: str, *, limit: int = 50, cursor: str | None = None
    ) -> tuple[tuple[OpenPrice, ...], str | None]:
        """Purchase prices visible to this kind, keyset paged."""
        ...

    async def suppliers(
        self, home: Home, *, limit: int = 50, cursor: str | None = None
    ) -> tuple[tuple[OpenSupplier, ...], str | None]:
        """The active supplier directory, keyset paged."""
        ...

    async def skus(
        self, home: Home, supplier_id: UUID, skus: tuple[str, ...]
    ) -> Mapping[str, OpenSku]:
        """The supplier's listings by SKU, for an open order's lines."""
        ...

    async def offer(
        self,
        home: Home,
        supplier_id: UUID,
        product_id: UUID,
        country: str,
        *,
        price_list_id: UUID | None = None,
    ) -> OpenCountryOffer | None:
        """The supplier's chosen or best offer of one product from one country."""
        ...

    async def sku_of(self, session: AsyncSession, org_id: UUID, product_id: UUID) -> str | None:
        """The SKU of a product in this home, for an event payload."""
        ...

    async def set_price(self, home: Home, org_id: UUID, sku: str, price: Decimal) -> OpenPrice:
        """Change a supplier's purchase price for the SKU and rebuild the listing."""
        ...

    async def set_stock(self, home: Home, org_id: UUID, sku: str, stock: int) -> OpenStock:
        """Change a supplier's stock for the SKU and rebuild the listing."""
        ...


OPEN_CATALOG: PortKey[OpenCatalog] = PortKey("catalog.open_catalog")
