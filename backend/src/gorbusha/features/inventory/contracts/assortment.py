"""The store's public assortment for other slices (the Telegram showcase)."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class StorefrontProduct:
    """One sellable store item: a bought good or a manual item."""

    ref: str
    sku: str
    name: str
    supplier_name: str
    category: str
    price: Decimal
    stock: int


@dataclass(frozen=True, slots=True)
class StorefrontPage:
    items: tuple[StorefrontProduct, ...]
    next_cursor: str | None


class StoreAssortment(Protocol):
    """The store's assortment as a public storefront may read it."""

    async def storefront(
        self,
        home: Home,
        org_id: UUID,
        *,
        query: str = "",
        cursor: str | None = None,
        limit: int = 50,
    ) -> StorefrontPage:
        """Items with a retail price and stock left, keyset paged."""
        ...

    async def by_ref(self, home: Home, org_id: UUID, ref: str) -> StorefrontProduct | None:
        """One item of the storefront by its callback reference."""
        ...

    async def categories(self, home: Home, org_id: UUID) -> tuple[str, ...]:
        """The categories of the storefront's sellable goods."""
        ...


STORE_ASSORTMENT: PortKey[StoreAssortment] = PortKey("inventory.store_assortment")
