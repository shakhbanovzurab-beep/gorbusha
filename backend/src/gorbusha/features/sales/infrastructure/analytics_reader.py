"""Paid sales read by the analytics projection (G6.1)."""

from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.sales.contracts.analytics import SalesAnalytics, StoreSalesTotals
from gorbusha.features.sales.infrastructure.records import Sale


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


SALES_ANALYTICS_READER = SalesAnalyticsReader()
