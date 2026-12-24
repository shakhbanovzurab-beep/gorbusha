"""The store's public assortment for other slices (the Telegram showcase)."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class StorefrontProduct:
    """One sellable store item: a bought good, a manual item or a supplier's broadcast good."""

    ref: str
    sku: str
    name: str
    category: str
    price: Decimal
    stock: int
    cost: Decimal = Decimal("0")
    country: str = ""
    # Прежние ссылки на тот же товар: корзины и избранное, собранные до объединения.
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class StorefrontPage:
    items: tuple[StorefrontProduct, ...]
    next_cursor: str | None


@dataclass(frozen=True, slots=True)
class StorefrontCategory:
    """One category of the store's platform tree, including its parent."""

    id: UUID
    name: str
    parent_id: UUID | None


class StoreAssortment(Protocol):
    """The store's assortment as a public storefront may read it."""

    async def storefront(  # noqa: PLR0913 — every storefront filter is named
        self,
        org_id: UUID,
        *,
        query: str = "",
        category: str | None = None,
        direct: bool = False,
        sort: str = "",
        cursor: str | None = None,
        limit: int = 50,
    ) -> StorefrontPage:
        """Items with a retail price and stock left, filtered and keyset paged.

        A category means its whole subtree; `direct` leaves only the goods filed in it itself.
        """
        ...

    async def all_products(self, org_id: UUID) -> tuple[StorefrontProduct, ...]:
        """Every sellable item of the storefront without paging, for search and export."""
        ...

    async def by_ref(self, org_id: UUID, ref: str) -> StorefrontProduct | None:
        """One item of the storefront by its callback reference."""
        ...

    async def categories(self, org_id: UUID) -> tuple[StorefrontCategory, ...]:
        """The store's platform category tree from its My products page."""
        ...


STORE_ASSORTMENT: PortKey[StoreAssortment] = PortKey("inventory.store_assortment")
