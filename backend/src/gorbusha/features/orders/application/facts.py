"""Order projections shared by send and the order routes (G2.3)."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.orders.infrastructure.records import (
    Order,
    OrderEvent,
    OrderItem,
)


@dataclass(frozen=True, slots=True)
class OrderItemFacts:
    """One snapshotted line of an order."""

    id: UUID
    product_id: UUID
    name: str
    sku: str | None
    quantity: int
    price: Decimal
    currency: str


@dataclass(frozen=True, slots=True)
class OrderEventFacts:
    """One event on the order's timeline."""

    id: UUID
    from_status: str | None
    to_status: str
    actor_user_id: UUID | None
    actor_side: str
    note: str
    created_at: datetime


@dataclass(frozen=True, slots=True)
class OrderFacts:
    """An order as a store or a supplier sees it."""

    id: UUID
    number: str
    store_id: UUID
    store_name: str
    store_city: str
    store_contact: str
    store_phone: str
    supplier_id: UUID
    supplier_name: str
    supplier_city: str
    supplier_contact: str
    supplier_phone: str
    status: str
    source: str
    payment: str
    delivery: str
    comment: str
    expected_at: datetime | None
    created_at: datetime
    updated_at: datetime
    items: tuple[OrderItemFacts, ...]
    events: tuple[OrderEventFacts, ...]

    @property
    def total(self) -> Decimal:
        return sum((item.price * item.quantity for item in self.items), Decimal("0"))

    @property
    def units(self) -> int:
        return sum(item.quantity for item in self.items)


async def order_facts(session: AsyncSession, order: Order) -> OrderFacts:
    """Load one order's lines and timeline."""
    items = list(
        await session.scalars(
            select(OrderItem)
            .where(OrderItem.order_id == order.id)
            .order_by(OrderItem.created_at, OrderItem.id)
        )
    )
    events = list(
        await session.scalars(
            select(OrderEvent)
            .where(OrderEvent.order_id == order.id)
            .order_by(OrderEvent.created_at, OrderEvent.id)
        )
    )
    return OrderFacts(
        id=order.id,
        number=order.number,
        store_id=order.org_id,
        store_name=order.store_name,
        store_city=order.store_city,
        store_contact=order.store_contact,
        store_phone=order.store_phone,
        supplier_id=order.supplier_org_id,
        supplier_name=order.supplier_name,
        supplier_city=order.supplier_city,
        supplier_contact=order.supplier_contact,
        supplier_phone=order.supplier_phone,
        status=order.status,
        source=order.source,
        payment=order.payment,
        delivery=order.delivery,
        comment=order.comment,
        expected_at=order.expected_at,
        created_at=order.created_at,
        updated_at=order.updated_at,
        items=tuple(
            OrderItemFacts(
                id=item.id,
                product_id=item.product_id,
                name=item.name,
                sku=item.sku,
                quantity=item.quantity,
                price=item.price,
                currency=item.currency,
            )
            for item in items
        ),
        events=tuple(
            OrderEventFacts(
                id=event.id,
                from_status=event.from_status,
                to_status=event.to_status,
                actor_user_id=event.actor_user_id,
                actor_side=event.actor_side,
                note=event.note,
                created_at=event.created_at,
            )
            for event in events
        ),
    )
