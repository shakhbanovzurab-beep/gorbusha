"""Linking a store's manual goods to the price list that brought or updated them."""

from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.inventory.infrastructure.records import (
    StorePriceListProduct,
    StoreProduct,
)


async def sync_price_list_products(
    session: AsyncSession,
    org_id: UUID,
    price_list_id: UUID,
    product_ids: set[UUID],
    *,
    replace: bool,
) -> int:
    """Link applied products to the list; on replace, drop the list's old orphans."""
    if product_ids:
        rows = [
            {"org_id": org_id, "price_list_id": price_list_id, "product_id": product_id}
            for product_id in product_ids
        ]
        await session.execute(
            pg_insert(StorePriceListProduct)
            .values(rows)
            .on_conflict_do_nothing(index_elements=["price_list_id", "product_id"])
        )
    if not replace:
        return 0
    old = set(
        await session.scalars(
            select(StorePriceListProduct.product_id).where(
                StorePriceListProduct.org_id == org_id,
                StorePriceListProduct.price_list_id == price_list_id,
            )
        )
    )
    stale = old - product_ids
    if not stale:
        return 0
    shared = set(
        await session.scalars(
            select(StorePriceListProduct.product_id).where(
                StorePriceListProduct.org_id == org_id,
                StorePriceListProduct.price_list_id != price_list_id,
                StorePriceListProduct.product_id.in_(stale),
            )
        )
    )
    await session.execute(
        delete(StorePriceListProduct).where(
            StorePriceListProduct.org_id == org_id,
            StorePriceListProduct.price_list_id == price_list_id,
            StorePriceListProduct.product_id.in_(stale),
        )
    )
    orphans = [product_id for product_id in stale if product_id not in shared]
    if orphans:
        await session.execute(
            delete(StoreProduct).where(
                StoreProduct.org_id == org_id,
                StoreProduct.manual.is_(True),
                StoreProduct.id.in_(orphans),
            )
        )
    return len(orphans)


async def linked_products(session: AsyncSession, org_id: UUID, price_list_id: UUID) -> set[UUID]:
    """The manual products a price list currently links."""
    return set(
        await session.scalars(
            select(StorePriceListProduct.product_id).where(
                StorePriceListProduct.org_id == org_id,
                StorePriceListProduct.price_list_id == price_list_id,
            )
        )
    )


async def shared_products(
    session: AsyncSession, org_id: UUID, price_list_id: UUID, product_ids: Iterable[UUID]
) -> set[UUID]:
    """The products among these that another price list of the store still links."""
    candidates = set(product_ids)
    if not candidates:
        return set()
    return set(
        await session.scalars(
            select(StorePriceListProduct.product_id).where(
                StorePriceListProduct.org_id == org_id,
                StorePriceListProduct.price_list_id != price_list_id,
                StorePriceListProduct.product_id.in_(candidates),
            )
        )
    )
