"""What analytics may read of a store's consumer sales (G6.1)."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class StoreSalesTotals:
    """Paid consumer sales of one store in a window and their margin."""

    count: int
    revenue: Decimal
    margin: Decimal


class SalesAnalytics(Protocol):
    """Reads paid sales for a daily projection."""

    async def totals_between(
        self, session: AsyncSession, start: datetime, end: datetime
    ) -> Mapping[UUID, StoreSalesTotals]:
        """Paid sales of each store whose sale moment falls in the window."""
        ...


SALES_ANALYTICS: PortKey[SalesAnalytics] = PortKey("sales.analytics")
