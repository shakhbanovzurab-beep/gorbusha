"""The order projection shared by the draft send and the order routes (G2.3)."""

from collections.abc import Mapping
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

from gorbusha.features.orders.application.facts import OrderEventFacts, OrderFacts, OrderItemFacts
from gorbusha.features.orders.application.order_list import OrderSummary
from gorbusha.features.orders.domain.orders import OrderStatus


class OrderItemOut(BaseModel):
    """One snapshotted order line."""

    id: UUID
    product_id: UUID
    name: str
    sku: str | None
    quantity: int
    price: Decimal
    currency: str
    country: str | None


class OrderEventOut(BaseModel):
    """One event of the order's timeline."""

    id: UUID
    from_status: str | None
    to_status: str
    actor_user_id: UUID | None
    actor_side: str
    note: str
    created_at: datetime


class OrderOut(BaseModel):
    """An order as either side sees it."""

    id: UUID
    number: str
    store_id: UUID
    store_name: str
    store_city: str
    store_contact: str
    store_phone: str
    store_profile: str
    store_address: str
    store_telegram: str
    store_avatar_url: str | None
    supplier_id: UUID
    supplier_name: str
    supplier_city: str
    supplier_contact: str
    supplier_phone: str
    supplier_avatar_url: str | None
    status: str
    source: str
    payment: str
    delivery: str
    comment: str
    expected_at: datetime | None
    created_at: datetime
    updated_at: datetime
    total: Decimal
    units: int
    items: list[OrderItemOut]
    events: list[OrderEventOut]


class OrderList(BaseModel):
    """The orders a draft became."""

    items: list[OrderOut]


class OrderPageOut(BaseModel):
    """One page of the account's orders, newest first."""

    items: list[OrderOut]
    next_cursor: str | None = None


class OrderCountsOut(BaseModel):
    """How many orders stand in each status."""

    sent: int
    processing: int
    packed: int
    shipped: int
    delivered: int
    cancelled: int


class CounterpartyOut(BaseModel):
    """An account with at least one order, for the list's filter."""

    id: UUID
    name: str
    orders: int


class OrderSummaryOut(BaseModel):
    """The whole history in numbers; the amount leaves cancelled orders out."""

    counts: OrderCountsOut
    amount: Decimal
    counterparties: list[CounterpartyOut]


def item_out(facts: OrderItemFacts) -> OrderItemOut:
    return OrderItemOut(
        id=facts.id,
        product_id=facts.product_id,
        name=facts.name,
        sku=facts.sku,
        quantity=facts.quantity,
        price=facts.price,
        currency=facts.currency,
        country=facts.country,
    )


def event_out(facts: OrderEventFacts) -> OrderEventOut:
    return OrderEventOut(
        id=facts.id,
        from_status=facts.from_status,
        to_status=facts.to_status,
        actor_user_id=facts.actor_user_id,
        actor_side=facts.actor_side,
        note=facts.note,
        created_at=facts.created_at,
    )


def counts_out(counts: Mapping[OrderStatus, int]) -> OrderCountsOut:
    return OrderCountsOut(**{status.value: count for status, count in counts.items()})


def summary_out(summary: OrderSummary) -> OrderSummaryOut:
    return OrderSummaryOut(
        counts=counts_out(summary.statuses),
        amount=summary.amount,
        counterparties=[
            CounterpartyOut(id=item.id, name=item.name, orders=item.orders)
            for item in summary.counterparties
        ],
    )


def order_out(facts: OrderFacts) -> OrderOut:
    return OrderOut(
        id=facts.id,
        number=facts.number,
        store_id=facts.store_id,
        store_name=facts.store_name,
        store_city=facts.store_city,
        store_contact=facts.store_contact,
        store_phone=facts.store_phone,
        store_profile=facts.store_profile,
        store_address=facts.store_address,
        store_telegram=facts.store_telegram,
        store_avatar_url=facts.store_avatar_url,
        supplier_id=facts.supplier_id,
        supplier_name=facts.supplier_name,
        supplier_city=facts.supplier_city,
        supplier_contact=facts.supplier_contact,
        supplier_phone=facts.supplier_phone,
        supplier_avatar_url=facts.supplier_avatar_url,
        status=facts.status,
        source=facts.source,
        payment=facts.payment,
        delivery=facts.delivery,
        comment=facts.comment,
        expected_at=facts.expected_at,
        total=facts.total,
        created_at=facts.created_at,
        updated_at=facts.updated_at,
        units=facts.units,
        items=[item_out(item) for item in facts.items],
        events=[event_out(event) for event in facts.events],
    )
