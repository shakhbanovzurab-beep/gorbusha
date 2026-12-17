"""Order projections shared by send and the order routes (G2.3)."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.orders.infrastructure.records import Order, OrderEvent, OrderItem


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
    return (await order_facts_many(session, (order,)))[0]


async def order_facts_many(
    session: AsyncSession, orders: Sequence[Order]
) -> tuple[OrderFacts, ...]:
    """Load several orders' lines and timelines in two queries instead of two per order."""
    if not orders:
        return ()
    ids = [order.id for order in orders]
    item_rows = list(
        await session.scalars(
            select(OrderItem)
            .where(OrderItem.order_id.in_(ids))
            .order_by(OrderItem.order_id, OrderItem.created_at, OrderItem.id)
        )
    )
    event_rows = list(
        await session.scalars(
            select(OrderEvent)
            .where(OrderEvent.order_id.in_(ids))
            .order_by(OrderEvent.order_id, OrderEvent.created_at, OrderEvent.id)
        )
    )
    items: dict[UUID, list[OrderItem]] = {}
    for item in item_rows:
        items.setdefault(item.order_id, []).append(item)
    events: dict[UUID, list[OrderEvent]] = {}
    for event in event_rows:
        events.setdefault(event.order_id, []).append(event)
    return tuple(
        _facts_of(order, items.get(order.id, ()), events.get(order.id, ())) for order in orders
    )


def _facts_of(order: Order, items: Sequence[OrderItem], events: Sequence[OrderEvent]) -> OrderFacts:
    return OrderFacts(
        id=order.id,
        number=order.number,
        store_id=order.org_id,
        store_name=order.store_name,
        store_city=order.store_city,
        store_contact=order.store_contact,
        store_phone=order.store_phone,
        store_profile=order.store_profile,
        store_address=order.store_address,
        store_telegram=order.store_telegram,
        store_avatar_url=None,
        supplier_id=order.supplier_org_id,
        supplier_name=order.supplier_name,
        supplier_city=order.supplier_city,
        supplier_contact=order.supplier_contact,
        supplier_phone=order.supplier_phone,
        supplier_avatar_url=None,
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


async def live_orders(
    session: AsyncSession,
    facts: Sequence[OrderFacts],
    ports: PortDirectory,
) -> tuple[OrderFacts, ...]:
    """The orders with the accounts' current names and avatars, snapshots fallback."""
    if not facts:
        return ()
    from gorbusha.features.workspaces.contracts.batches import (  # noqa: PLC0415
        ACCOUNT_AVATAR_URLS,
        PUBLIC_ACCOUNTS,
    )

    ids = {fact.store_id for fact in facts} | {fact.supplier_id for fact in facts}
    accounts = await ports.get(PUBLIC_ACCOUNTS).public_accounts(session, ids)
    avatars = await ports.get(ACCOUNT_AVATAR_URLS).urls(ids, session=session)
    return tuple(
        replace(
            fact,
            store_name=accounts[fact.store_id].name
            if fact.store_id in accounts
            else fact.store_name,
            supplier_name=(
                accounts[fact.supplier_id].name
                if fact.supplier_id in accounts
                else fact.supplier_name
            ),
            store_avatar_url=avatars.get(fact.store_id),
            supplier_avatar_url=avatars.get(fact.supplier_id),
        )
        for fact in facts
    )
