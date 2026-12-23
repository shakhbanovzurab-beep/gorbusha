"""The rows one supplier's order is written as: the order, its lines, holds and first event."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.ids import new_id
from gorbusha.features.catalog.contracts.market import MarketQuote
from gorbusha.features.orders.application.draft_lines import LineKey
from gorbusha.features.orders.application.numbers import next_order_number
from gorbusha.features.orders.contracts.events import OrderCreated
from gorbusha.features.orders.domain.orders import (
    ActorSide,
    OrderSource,
    OrderStatus,
    ReservationState,
)
from gorbusha.features.orders.infrastructure.records import (
    Order,
    OrderDraft,
    OrderDraftItem,
    OrderEvent,
    OrderItem,
    OrderReservation,
)
from gorbusha.features.workspaces.contracts import AccountFacts

EXPECTED_DAYS: Final = 3


@dataclass(frozen=True, slots=True)
class OrderOrigin:
    """Where an order comes from and, for an external caller, its idempotency facts."""

    source: OrderSource = OrderSource.CABINET
    idempotency_key: str | None = None
    idempotency_hash: str | None = None


@dataclass(frozen=True, slots=True)
class SendContext:
    """What every order of one send shares: the draft, the buyer, the quotes and the moment."""

    draft: OrderDraft
    user_id: UUID
    quotes: Mapping[LineKey, MarketQuote]
    store: AccountFacts | None
    origin: OrderOrigin
    now: datetime


async def write_order(
    session: AsyncSession,
    outbox: EventOutbox,
    context: SendContext,
    supplier_id: UUID,
    items: Sequence[OrderDraftItem],
) -> Order:
    """One supplier's order with its lines, held reservations, timeline and event."""
    draft, store, origin = context.draft, context.store, context.origin
    quote = context.quotes[(supplier_id, items[0].product_id, items[0].country)]
    order = Order(
        id=new_id(),
        number=await next_order_number(session),
        draft_id=draft.id,
        org_id=draft.org_id,
        supplier_org_id=supplier_id,
        store_name="" if store is None else store.name or "Store",
        store_city="" if store is None else store.city,
        store_contact="" if store is None else store.contact_name,
        store_phone="" if store is None else store.phone,
        store_profile="" if store is None or store.store is None else store.store.profile,
        store_address="" if store is None else store.address,
        store_telegram=""
        if store is None or store.store is None
        else store.store.telegram_username,
        supplier_name=items[0].supplier_name or quote.supplier_name,
        supplier_city=quote.supplier_city,
        supplier_contact=quote.supplier_contact,
        supplier_phone=quote.supplier_phone,
        status=OrderStatus.SENT,
        source=origin.source,
        api_idempotency_key=origin.idempotency_key,
        api_idempotency_hash=origin.idempotency_hash,
        payment=draft.payment,
        delivery=draft.delivery,
        comment=draft.comment,
        expected_at=context.now + timedelta(days=EXPECTED_DAYS),
        created_at=context.now,
        updated_at=context.now,
    )
    session.add(order)
    await session.flush()
    for item in items:
        session.add_all(_line(context, order, item))
    session.add(
        OrderEvent(
            id=new_id(),
            order_id=order.id,
            org_id=order.org_id,
            supplier_org_id=supplier_id,
            from_status=None,
            to_status=OrderStatus.SENT,
            actor_user_id=context.user_id,
            actor_side=ActorSide.STORE,
            note="draft sent",
            created_at=context.now,
        )
    )
    await outbox.add(
        session,
        OrderCreated(
            order_id=order.id,
            store_org_id=order.org_id,
            supplier_org_id=supplier_id,
            status=OrderStatus.SENT.value,
            created_at=context.now,
        ),
    )
    return order


def _line(
    context: SendContext, order: Order, item: OrderDraftItem
) -> tuple[OrderItem, OrderReservation]:
    quote = context.quotes[(order.supplier_org_id, item.product_id, item.country)]
    return (
        OrderItem(
            id=new_id(),
            order_id=order.id,
            org_id=order.org_id,
            supplier_org_id=order.supplier_org_id,
            product_id=item.product_id,
            country=item.country,
            name=item.name,
            sku=item.sku,
            quantity=item.quantity,
            price=item.price,
            cost=quote.purchase_price,
            currency=item.currency,
            created_at=context.now,
        ),
        OrderReservation(
            id=new_id(),
            order_id=order.id,
            org_id=order.org_id,
            supplier_org_id=order.supplier_org_id,
            product_id=item.product_id,
            country=item.country,
            quantity=item.quantity,
            state=ReservationState.HELD,
            created_at=context.now,
            updated_at=context.now,
        ),
    )
