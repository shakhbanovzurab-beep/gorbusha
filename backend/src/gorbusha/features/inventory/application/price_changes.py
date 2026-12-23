"""Announcing the store's effective prices to the sales that still wait for payment."""

from collections.abc import Collection, Iterable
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
        goods = tuple(item for item in goods if item.id in wanted or item.product_id in wanted)
    changes = price_changes(goods)
    if changes:
        await ports.get(PENDING_SALE_PRICES).product_prices_changed(session, org_id, changes)


def price_changes(goods: Iterable[AssortmentItem]) -> tuple[ProductPriceChange, ...]:
    """One effective price per SKU; a good in stock wins over a sold-out one of the same SKU."""
    chosen: dict[str, AssortmentItem] = {}
    for item in goods:
        key = price_key(item.sku)
        if not key or item.retail_price is None:
            continue
        known = chosen.get(key)
        if known is None or (known.stock <= 0 < item.stock):
            chosen[key] = item
    return tuple(
        ProductPriceChange(item.sku, item.purchase_price, item.retail_price)
        for item in chosen.values()
        if item.retail_price is not None
    )


class StorePriceReader:
    """The store's effective prices for a slice that writes a sale at them."""

    def __init__(self, ports: PortDirectory) -> None:
        self._ports = ports

    async def current(self, session: AsyncSession, org_id: UUID) -> tuple[ProductPriceChange, ...]:
        """Every priced good of the assortment, read in the caller's transaction."""
        return price_changes(await read_assortment(session, self._ports, org_id))
