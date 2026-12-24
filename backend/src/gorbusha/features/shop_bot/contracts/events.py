"""Showcase events other slices may consume (order requests)."""

from decimal import Decimal
from typing import ClassVar
from uuid import UUID

from gorbusha.core.events.domain_event import DomainEvent, EventCode


class ShopOrderCreated(DomainEvent):
    """A buyer submitted a request; nothing was paid or reserved."""

    event_type: ClassVar[str] = "shop_bot.order.created"
    version: ClassVar[int] = 1
    org_id: UUID
    order_id: UUID
    status: EventCode
    total: Decimal


class ShopOrderStatusChanged(DomainEvent):
    """The manager moved a request to another status."""

    event_type: ClassVar[str] = "shop_bot.order.status_changed"
    version: ClassVar[int] = 1
    org_id: UUID
    order_id: UUID
    status: EventCode


class ShopOrderItemsChanged(DomainEvent):
    """The store changed what a request consists of; its buyer is told of it."""

    event_type: ClassVar[str] = "shop_bot.order.items_changed"
    version: ClassVar[int] = 1
    org_id: UUID
    order_id: UUID
    total: Decimal


SHOP_BOT_EVENTS: tuple[type[DomainEvent], ...] = (
    ShopOrderCreated,
    ShopOrderStatusChanged,
    ShopOrderItemsChanged,
)
