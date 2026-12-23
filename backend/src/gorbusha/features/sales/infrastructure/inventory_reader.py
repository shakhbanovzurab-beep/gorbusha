"""The store's paid sale lines for the inventory slice (G11.1)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.sales.contracts.inventory import (
    PendingLine,
    SoldLine,
    SoldName,
    SoldPace,
    StoreSales,
)
from gorbusha.features.sales.infrastructure.records import Sale, SaleItem

# Канал присылает артикул как есть: «APP3» и «app3» — один товар, их продажи складываются.
SKU = func.lower(func.trim(SaleItem.sku))
LATEST_NAME = func.array_agg(aggregate_order_by(SaleItem.name, SaleItem.created_at.desc()))[1]


class StoreSalesReader(StoreSales):
    """Reads the database; the inventory transaction carries the store's scope."""

    async def sold_lines(self, session: AsyncSession, store_org_id: UUID) -> tuple[SoldLine, ...]:
        rows = await session.execute(
            select(SKU, func.sum(SaleItem.quantity))
            .join(Sale, Sale.id == SaleItem.sale_id)
            .where(Sale.org_id == store_org_id, Sale.status == "paid", SaleItem.sku != "")
            .group_by(SKU)
            .order_by(SKU)
        )
        return tuple(SoldLine(sku=sku, quantity=int(quantity)) for sku, quantity in rows)

    async def pace(
        self, session: AsyncSession, store_org_id: UUID, since: datetime
    ) -> tuple[SoldPace, ...]:
        recent = func.sum(SaleItem.quantity).filter(Sale.occurred_at >= since)
        rows = await session.execute(
            select(SKU, func.coalesce(recent, 0), func.max(Sale.occurred_at))
            .join(Sale, Sale.id == SaleItem.sale_id)
            .where(Sale.org_id == store_org_id, Sale.status == "paid", SaleItem.sku != "")
            .group_by(SKU)
        )
        return tuple(SoldPace(sku, int(units), last) for sku, units, last in rows)

    async def pending_lines(
        self, session: AsyncSession, store_org_id: UUID
    ) -> tuple[PendingLine, ...]:
        rows = await session.execute(
            select(SKU, LATEST_NAME, func.sum(SaleItem.quantity))
            .join(Sale, Sale.id == SaleItem.sale_id)
            .where(Sale.org_id == store_org_id, Sale.status == "pending", SaleItem.sku != "")
            .group_by(SKU)
            .order_by(SKU)
        )
        return tuple(PendingLine(sku, name, int(quantity)) for sku, name, quantity in rows)

    async def names(
        self, session: AsyncSession, store_org_id: UUID, skus: tuple[str, ...]
    ) -> tuple[SoldName, ...]:
        if not skus:
            return ()
        rows = await session.execute(
            select(SKU, LATEST_NAME)
            .where(SaleItem.org_id == store_org_id, SKU.in_(skus))
            .group_by(SKU)
        )
        return tuple(SoldName(sku, name) for sku, name in rows)


STORE_SALES_READER = StoreSalesReader()
