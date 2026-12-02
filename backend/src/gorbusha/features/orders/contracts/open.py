"""What the open API reads and writes of orders (G5.2-G5.3)."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class OpenOrder:
    id: UUID
    number: str
    store_id: UUID
    supplier_id: UUID
    status: str
    total: Decimal
    currency: str
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class OpenOrderFilter:
    """The open order list's filters and keyset page."""

    status: str | None = None
    since: datetime | None = None
    limit: int = 50
    cursor: str | None = None


@dataclass(frozen=True, slots=True)
class OpenOrderChange:
    """A status transition requested by the key's side."""

    order_id: UUID
    status: str


@dataclass(frozen=True, slots=True)
class OpenOrderDraft:
    """A new order resolved from catalogue SKUs."""

    user_id: UUID
    supplier_id: UUID
    lines: tuple[OpenOrderLine, ...]
    comment: str = ""
    delivery: str = "courier"
    idempotency_key: str | None = None
    request_hash: str | None = None


@dataclass(frozen=True, slots=True)
class OpenOrderPage:
    items: tuple[OpenOrder, ...]
    next_cursor: str | None


@dataclass(frozen=True, slots=True)
class OpenStore:
    id: UUID
    name: str
    city: str
    orders_30d: int
    total_30d: Decimal


@dataclass(frozen=True, slots=True)
class OpenOrderLine:
    product_id: UUID
    quantity: int


class OpenOrders(Protocol):
    """Orders of one side, their transition and the supplier's client stores."""

    async def list(
        self,
        home: Home,
        org_id: UUID,
        kind: str,
        filters: OpenOrderFilter,
    ) -> OpenOrderPage:
        """One side's orders, newest first, keyset paged."""
        ...

    async def get(
        self,
        session: AsyncSession,
        org_id: UUID,
        kind: str,
        order_id: UUID,
    ) -> OpenOrder | None:
        """One order of this side, for an event payload."""
        ...

    async def transition(
        self, home: Home, org_id: UUID, kind: str, user_id: UUID, change: OpenOrderChange
    ) -> OpenOrder:
        """Move the order when this side may."""
        ...

    async def create(self, home: Home, org_id: UUID, draft: OpenOrderDraft) -> OpenOrder:
        """Create a sent order from resolved catalogue lines."""
        ...

    async def stores(
        self, home: Home, supplier_id: UUID, *, limit: int = 50, cursor: str | None = None
    ) -> tuple[tuple[OpenStore, ...], str | None]:
        """The stores that ordered from this supplier in the last 30 days."""
        ...


OPEN_ORDERS: PortKey[OpenOrders] = PortKey("orders.open_orders")
