"""The store's paid sale lines for the inventory slice (G11.1)."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.sales.contracts.inventory import SoldLine, StoreSales
from gorbusha.features.sales.infrastructure.records import Sale, SaleItem


class StoreSalesReader(StoreSales):
    """Reads the session's home; the inventory transaction carries the store's scope."""

    async def sold_lines(self, session: AsyncSession, store_org_id: UUID) -> tuple[SoldLine, ...]:
        rows = await session.execute(
            select(SaleItem.sku, func.sum(SaleItem.quantity))
            .join(Sale, Sale.id == SaleItem.sale_id)
            .where(
                Sale.org_id == store_org_id,
                Sale.status == "paid",
                SaleItem.sku != "",
            )
            .group_by(SaleItem.sku)
            .order_by(SaleItem.sku)
        )
        return tuple(SoldLine(sku=sku, quantity=int(quantity)) for sku, quantity in rows)


STORE_SALES_READER = StoreSalesReader()
