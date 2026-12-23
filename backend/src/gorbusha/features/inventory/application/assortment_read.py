"""Reading the store's whole assortment inside the caller's transaction."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.markup_row import read_markup
from gorbusha.features.inventory.application.product_rows import setting_of
from gorbusha.features.inventory.domain.products import (
    AssortmentItem,
    Purchase,
    Setting,
    Sold,
    build_assortment,
)
from gorbusha.features.inventory.infrastructure.records import StoreProduct
from gorbusha.features.orders.contracts.inventory import STORE_PURCHASES
from gorbusha.features.sales.contracts.inventory import STORE_SALES


async def read_assortment(
    session: AsyncSession, ports: PortDirectory, org_id: UUID
) -> tuple[AssortmentItem, ...]:
    """Everything the store can sell, with its effective prices and stock."""
    purchases = await ports.get(STORE_PURCHASES).delivered_lines(session, org_id)
    sold = await ports.get(STORE_SALES).sold_lines(session, org_id)
    return build_assortment(
        tuple(
            Purchase(
                product_id=line.product_id,
                sku=line.sku,
                name=line.name,
                supplier_name=line.supplier_name,
                quantity=line.quantity,
                price=line.price,
                delivered_at=line.delivered_at,
            )
            for line in purchases
        ),
        tuple(Sold(line.sku, line.quantity) for line in sold),
        await read_settings(session, org_id),
        await read_markup(session, org_id),
    )


async def read_settings(session: AsyncSession, org_id: UUID) -> tuple[Setting, ...]:
    """Every product row of the store: manual items and settings of bought goods."""
    rows = await session.scalars(
        select(StoreProduct)
        .where(StoreProduct.org_id == org_id)
        .order_by(StoreProduct.created_at, StoreProduct.id)
    )
    return tuple(setting_of(row) for row in rows)
