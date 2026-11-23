"""What the open API reads of a store's sales (G5.2)."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.keys import PortKey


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
        home: Home,
        org_id: UUID,
        *,
        since: datetime | None = None,
        limit: int = 50,
        cursor: str | None = None,
    ) -> OpenSalePage:
        """The store's sales, newest first, keyset paged."""
        ...


OPEN_SALES: PortKey[OpenSales] = PortKey("sales.open_sales")
