"""What the store's inventory may read of its delivered orders (G11.1).

The inventory slice never touches the orders tables: it asks this port for the lines of
the store's delivered orders in the transaction it opened. A line carries the id of the good,
the SKU, the name, the supplier, the quantity and the price the store paid. The id is
`catalog.contracts.supply.good_id`: a product ordered from two named countries is two goods.
Goods on their
way and goods still in a draft are read apart: they are not the store's yet (ADR 0125).
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import Cardinality, PortKey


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
    # Код страны, которую назвал заказ; пусто — не названа.
    country: str = ""


@dataclass(frozen=True, slots=True)
class OpenPurchase:
    """The units of one product the store ordered or is about to order."""

    product_id: UUID
    # В отправленных, ещё не доставленных заказах.
    incoming: int
    # В черновике закупки: поставщик о них не знает.
    drafted: int


@dataclass(frozen=True, slots=True)
class OrderedLine:
    """The units of one product in one order the supplier has or will deliver."""

    product_id: UUID
    quantity: int
    # Товар поставщика, к которому строка относится, без страны (`good_id`).
    supplier_product_id: UUID


class StorePurchases(Protocol):
    """What one store bought, is waiting for and is about to order."""

    async def delivered_lines(
        self, session: AsyncSession, store_org_id: UUID
    ) -> tuple[PurchaseLine, ...]:
        """Every line of the store's delivered orders, oldest delivery first."""
        ...

    async def open_purchases(
        self, session: AsyncSession, store_org_id: UUID
    ) -> tuple[OpenPurchase, ...]:
        """The undelivered and the drafted units of every product, one row per product."""
        ...

    async def order_lines(
        self, session: AsyncSession, store_org_id: UUID, order_id: UUID
    ) -> tuple[OrderedLine, ...]:
        """The products of one of the store's orders; nothing for a cancelled one."""
        ...


class PurchaseRemovals(Protocol):
    """A slice that counts the store's purchases and must know when one leaves its list."""

    async def order_removed(
        self, session: AsyncSession, store_org_id: UUID, lines: tuple[OrderedLine, ...]
    ) -> None:
        """Follow the removal in its own transaction: afterwards the store cannot see the order."""
        ...


STORE_PURCHASES: PortKey[StorePurchases] = PortKey("orders.store_purchases")
PURCHASE_REMOVALS: PortKey[PurchaseRemovals] = PortKey("orders.purchase_removals", Cardinality.MANY)
