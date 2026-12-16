"""The order facts other slices may subscribe to (G2.5)."""

from datetime import datetime
from typing import ClassVar
from uuid import UUID

from gorbusha.core.events.domain_event import DomainEvent, EventCode


class OrderCreated(DomainEvent):
    """A store's draft became one supplier's order."""

    event_type: ClassVar[str] = "orders.order.created"
    version: ClassVar[int] = 1

    order_id: UUID
    store_org_id: UUID
    supplier_org_id: UUID
    status: EventCode
    # The order's business day; a consumer projects the day the order was made, not the event's.
    created_at: datetime | None = None


class OrderStatusChanged(DomainEvent):
    """One side moved the order to a new canonical status."""

    event_type: ClassVar[str] = "orders.order.status_changed"
    version: ClassVar[int] = 1

    order_id: UUID
    store_org_id: UUID
    supplier_org_id: UUID
    from_status: EventCode | None
    to_status: EventCode
    actor_side: EventCode
    # The order's own creation moment, so a late status change rebuilds the right day.
    created_at: datetime | None = None


class OrderDeleted(DomainEvent):
    """A side hid an order from its own view; consumers rebuild the day it belonged to."""

    event_type: ClassVar[str] = "orders.order.deleted"
    version: ClassVar[int] = 1

    order_id: UUID
    store_org_id: UUID
    supplier_org_id: UUID
    actor_side: EventCode
    created_at: datetime | None = None


ORDERS_EVENTS: tuple[type[DomainEvent], ...] = (OrderCreated, OrderStatusChanged, OrderDeleted)
