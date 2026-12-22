"""What analytics may read of orders and drafts (G6.1).

The projection never touches orders' tables: it asks this port for the day's snapshots in
the transaction the rebuild opened. Snapshots carry the order's own numbers and ids only.
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class OrderLineSnapshot:
    """One order line as it was snapshotted when the order was sent."""

    product_id: UUID
    name: str
    sku: str | None
    quantity: int
    price: Decimal
    cost: Decimal


@dataclass(frozen=True, slots=True)
class OrderSnapshot:
    """One order of the day, with its lines, as both sides read it."""

    id: UUID
    number: str
    store_org_id: UUID
    supplier_org_id: UUID
    store_name: str
    supplier_name: str
    status: str
    created_at: datetime
    items: tuple[OrderLineSnapshot, ...]
    store_deleted: bool = False
    supplier_deleted: bool = False

    @property
    def to_itself(self) -> bool:
        """Whether the store ordered its own goods: no purchase and no sale between accounts."""
        return self.store_org_id == self.supplier_org_id

    @property
    def units(self) -> int:
        """The number of products in the order's lines."""
        return sum(item.quantity for item in self.items)

    @property
    def amount(self) -> Decimal:
        """The value of the order's lines at their snapshotted sale prices."""
        return sum((item.price * item.quantity for item in self.items), Decimal())

    @property
    def cost(self) -> Decimal:
        """The value of the order's lines at their snapshotted purchase prices."""
        return sum((item.cost * item.quantity for item in self.items), Decimal())


class OrdersAnalytics(Protocol):
    """Reads orders and drafts for a daily projection."""

    async def created_between(
        self, session: AsyncSession, start: datetime, end: datetime
    ) -> tuple[OrderSnapshot, ...]:
        """Every order created in the window, with its lines, oldest first."""
        ...

    async def purchased_units(
        self,
        session: AsyncSession,
        store_id: UUID,
        start: datetime,
        end: datetime,
    ) -> int:
        """Units the store bought from other accounts in the window, excluding cancelled."""
        ...

    async def status_counts(
        self, session: AsyncSession, account_ids: Collection[UUID], *, as_supplier: bool
    ) -> Mapping[UUID, Mapping[str, int]]:
        """Current order counts by status for each account, on its own side."""
        ...

    async def draft_counts(
        self, session: AsyncSession, store_ids: Collection[UUID]
    ) -> Mapping[UUID, int]:
        """How many open drafts each store holds."""
        ...


ORDERS_ANALYTICS: PortKey[OrdersAnalytics] = PortKey("orders.analytics")
