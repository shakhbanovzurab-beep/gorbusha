"""The store's public assortment for other slices (the Telegram showcase)."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class StorefrontProduct:
    """One sellable store item: a bought good or a manual item."""

    ref: str
    sku: str
    name: str
    category: str
    price: Decimal
    stock: int
    cost: Decimal = Decimal("0")


@dataclass(frozen=True, slots=True)
class StorefrontPage:
    items: tuple[StorefrontProduct, ...]
    next_cursor: str | None


class StoreAssortment(Protocol):
    """The store's assortment as a public storefront may read it."""

    async def storefront(
        self,
        org_id: UUID,
        *,
        query: str = "",
        category: str | None = None,
        cursor: str | None = None,
        limit: int = 50,
    ) -> StorefrontPage:
        """Items with a retail price and stock left, filtered and keyset paged."""
        ...

    async def by_ref(self, org_id: UUID, ref: str) -> StorefrontProduct | None:
        """One item of the storefront by its callback reference."""
        ...

    async def categories(self, org_id: UUID) -> tuple[str, ...]:
        """The store's own categories from Its My products page."""
        ...


STORE_ASSORTMENT: PortKey[StoreAssortment] = PortKey("inventory.store_assortment")
