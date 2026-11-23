"""The order facts other slices may subscribe to (G2.5)."""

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


ORDERS_EVENTS: tuple[type[DomainEvent], ...] = (OrderCreated, OrderStatusChanged)
