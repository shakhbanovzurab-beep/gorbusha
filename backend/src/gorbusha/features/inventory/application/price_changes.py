"""Announcing the store's effective prices to the sales that still wait for payment."""

from collections.abc import Collection, Iterable
from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.assortment_read import read_assortment
from gorbusha.features.inventory.domain.products import AssortmentItem
from gorbusha.features.sales.contracts.prices import (
    PENDING_SALE_PRICES,
    ProductPriceChange,
    price_key,
)


async def announce_prices(
    session: AsyncSession,
    ports: PortDirectory,
    org_id: UUID,
    only: Collection[UUID] | None = None,
) -> None:
    """Bring the store's pending sales to its current prices, in the writer's transaction.

    The prices and the sales commit together: a crash between them cannot leave a sale at an
    old price. `only` narrows the goods to these rows or bought products; without it every
    good is announced, which also mends a sale an earlier failure left behind. The caller
    takes the account's trade lock before its first write.
    """
    await session.flush()
    goods = await read_assortment(session, ports, org_id)
    if only is not None:
        wanted = frozenset(only)
        goods = tuple(item for item in goods if not wanted.isdisjoint(_refs(item)))
    changes = price_changes(goods)
    if changes:
        await ports.get(PENDING_SALE_PRICES).product_prices_changed(session, org_id, changes)


def _refs(item: AssortmentItem) -> tuple[UUID, ...]:
    """The rows and bought products the good is made of."""
    merged = () if item.supply is None else (*item.supply.rows, *item.supply.products)
    return (*(ref for ref in (item.id, item.product_id) if ref is not None), *merged)


def price_changes(goods: Iterable[AssortmentItem]) -> tuple[ProductPriceChange, ...]:
    """One effective price per SKU; a good in stock wins over a sold-out one of the same SKU.

    A position made of several goods has one price, and a sale may name any of their SKUs.
    """
    chosen: dict[str, tuple[AssortmentItem, str]] = {}
    for item in goods:
        if item.retail_price is None:
            continue
        for sku in (item.sku,) if item.supply is None else item.supply.skus:
            key = price_key(sku)
            known = chosen.get(key)
            if key and (known is None or (known[0].stock <= 0 < item.stock)):
                chosen[key] = item, sku
    return tuple(
        ProductPriceChange(sku, cost_basis(item), item.retail_price)
        for item, sku in chosen.values()
        if item.retail_price is not None
    )


def cost_basis(item: AssortmentItem) -> Decimal | None:
    """What a unit of the good costs the store: its own purchase, or the supplier's price."""
    return item.purchase_price if item.supply is None else item.supply.cost


class StorePriceReader:
    """The store's effective prices for a slice that writes a sale at them."""

    def __init__(self, ports: PortDirectory) -> None:
        self._ports = ports

    async def current(self, session: AsyncSession, org_id: UUID) -> tuple[ProductPriceChange, ...]:
        """Every priced good of the assortment, read in the caller's transaction."""
        return price_changes(await read_assortment(session, self._ports, org_id))
