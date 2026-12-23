"""Reading the store's whole assortment inside the caller's transaction."""

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.markup_row import read_markup
from gorbusha.features.inventory.application.product_rows import setting_of
from gorbusha.features.inventory.application.supply_read import SupplyRead, read_supply
from gorbusha.features.inventory.domain.markup import StoreMarkup
from gorbusha.features.inventory.domain.positions import merge_supply
from gorbusha.features.inventory.domain.products import (
    AssortmentItem,
    Purchase,
    Setting,
    Sold,
    build_assortment,
)
from gorbusha.features.inventory.infrastructure.records import StoreProduct
from gorbusha.features.orders.contracts.inventory import STORE_PURCHASES, PurchaseLine
from gorbusha.features.sales.contracts.inventory import STORE_SALES, SoldLine


@dataclass(frozen=True, slots=True)
class StoreGoods:
    """The store's own goods as they stand without the suppliers, and what they came from."""

    items: tuple[AssortmentItem, ...]
    purchases: tuple[PurchaseLine, ...]
    sold: tuple[SoldLine, ...]
    markup: StoreMarkup | None


async def read_assortment(
    session: AsyncSession, ports: PortDirectory, org_id: UUID
) -> tuple[AssortmentItem, ...]:
    """Everything the store can sell, with its effective prices and stock.

    With the suppliers' goods switched on, the store's own goods meet them here, on every read
    (ADR 0125): the suppliers' prices and stock are always the current ones.
    """
    items, _ = await read_positions(session, ports, org_id)
    return items


async def read_positions(
    session: AsyncSession, ports: PortDirectory, org_id: UUID
) -> tuple[tuple[AssortmentItem, ...], SupplyRead | None]:
    """The assortment and, while the broadcast is on, what it was merged with."""
    own = await read_store_goods(session, ports, org_id)
    supply = await read_supply(session, ports, org_id, own.items, (own.sold, own.markup))
    if supply is None:
        return own.items, None
    return merge_supply(own.items, supply.view), supply


async def read_store_goods(session: AsyncSession, ports: PortDirectory, org_id: UUID) -> StoreGoods:
    """The store's bought and manual goods alone."""
    purchases = await ports.get(STORE_PURCHASES).delivered_lines(session, org_id)
    sold = await ports.get(STORE_SALES).sold_lines(session, org_id)
    markup = await read_markup(session, org_id)
    items = build_assortment(
        tuple(
            Purchase(
                product_id=line.product_id,
                sku=line.sku,
                name=line.name,
                supplier_name=line.supplier_name,
                quantity=line.quantity,
                price=line.price,
                delivered_at=line.delivered_at,
                country=line.country,
            )
            for line in purchases
        ),
        tuple(Sold(line.sku, line.quantity) for line in sold),
        await read_settings(session, org_id),
        markup,
    )
    return StoreGoods(items, purchases, sold, markup)


async def read_settings(session: AsyncSession, org_id: UUID) -> tuple[Setting, ...]:
    """Every product row of the store: manual items and settings of bought goods."""
    rows = await session.scalars(
        select(StoreProduct)
        .where(StoreProduct.org_id == org_id)
        .order_by(StoreProduct.created_at, StoreProduct.id)
    )
    return tuple(setting_of(row) for row in rows)
