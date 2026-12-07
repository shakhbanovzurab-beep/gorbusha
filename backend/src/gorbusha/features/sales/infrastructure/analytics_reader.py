"""Paid sales read by the analytics projection (G6.1)."""

from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.sales.contracts.analytics import (
    SalesAnalytics,
    StoreSaleLine,
    StoreSalesTotals,
)
from gorbusha.features.sales.infrastructure.records import Sale, SaleItem


class SalesAnalyticsReader(SalesAnalytics):
    """Reads the session's home; the sweep transaction sees every store."""

    async def totals_between(
        self, session: AsyncSession, start: datetime, end: datetime
    ) -> Mapping[UUID, StoreSalesTotals]:
        rows = await session.execute(
            select(
                Sale.org_id,
                func.count(),
                func.coalesce(func.sum(Sale.total), 0),
                func.coalesce(func.sum(Sale.margin), 0),
            )
            .where(
                Sale.status == "paid",
                Sale.occurred_at >= start,
                Sale.occurred_at < end,
            )
            .group_by(Sale.org_id)
        )
        return {
            org_id: StoreSalesTotals(
                count=int(count), revenue=Decimal(str(revenue)), margin=Decimal(str(margin))
            )
            for org_id, count, revenue, margin in rows
        }

    async def lines_between(
        self, session: AsyncSession, start: datetime, end: datetime
    ) -> tuple[StoreSaleLine, ...]:
        rows = await session.execute(
            select(
                Sale.org_id,
                SaleItem.sku,
                SaleItem.name,
                func.coalesce(func.sum(SaleItem.quantity), 0),
                func.coalesce(func.sum(SaleItem.price * SaleItem.quantity), 0),
            )
            .join(SaleItem, SaleItem.sale_id == Sale.id)
            .where(
                Sale.status == "paid",
                Sale.occurred_at >= start,
                Sale.occurred_at < end,
            )
            .group_by(Sale.org_id, SaleItem.sku, SaleItem.name)
        )
        return tuple(
            StoreSaleLine(
                org_id=org_id,
                sku=str(sku),
                name=str(name),
                quantity=int(quantity),
                revenue=Decimal(str(revenue)),
            )
            for org_id, sku, name, quantity, revenue in rows
        )


SALES_ANALYTICS_READER = SalesAnalyticsReader()
