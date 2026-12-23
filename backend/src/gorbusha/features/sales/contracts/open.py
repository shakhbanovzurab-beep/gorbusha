"""What the open API reads of a store's sales (G5.2)."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import PortKey
from gorbusha.features.sales.domain.sales import SaleDraft


@dataclass(frozen=True, slots=True)
class OpenSale:
    id: UUID
    number: str
    store_id: UUID
    channel: str
    status: str
    total: Decimal
    occurred_at: datetime


@dataclass(frozen=True, slots=True)
class OpenSalePage:
    items: tuple[OpenSale, ...]
    next_cursor: str | None


class OpenSales(Protocol):
    """A store's sales for an external CRM."""

    async def list(
        self,
        org_id: UUID,
        *,
        since: datetime | None = None,
        limit: int = 50,
        cursor: str | None = None,
    ) -> OpenSalePage:
        """The store's sales, newest first, keyset paged."""
        ...

    async def get(self, session: AsyncSession, org_id: UUID, sale_id: UUID) -> OpenSale | None:
        """One sale of the store, for an event payload."""
        ...

    async def record(
        self,
        org_id: UUID,
        draft: SaleDraft,
        idempotency_key: str,
        *,
        session: AsyncSession | None = None,
    ) -> OpenSale:
        """Record one sale from the store's channel; a retry is the same sale.

        With `session` the sale is written in the caller's transaction of the same store; a
        refused draft raises before anything is written.
        """
        ...


OPEN_SALES: PortKey[OpenSales] = PortKey("sales.open_sales")
