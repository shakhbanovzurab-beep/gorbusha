"""Analytics' consumers: mark the business day an event changed (G6.1).

The handler writes one marker in the delivery's transaction; the rebuild task reads the
sources. A redelivery writes the same marker, and the delivery mark means it is not
executed twice anyway.
"""

from datetime import datetime, timedelta
from typing import Any, Final

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.domain_event import DomainEvent
from gorbusha.core.events.subscriptions import EventHandler, EventSubscription, ReceivedEvent
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.analytics.application.pending import mark_pending
from gorbusha.features.catalog.contracts.events import PriceChanged, PriceListUpdated, StockChanged
from gorbusha.features.orders.contracts.events import OrderCreated, OrderDeleted, OrderStatusChanged
from gorbusha.features.sales.contracts.events import SaleDeleted, SaleRecorded

DEADLINE: Final = timedelta(seconds=30)


def subscriptions(business: BusinessCalendar) -> tuple[EventSubscription[Any], ...]:
    """One consumer per source event; the names are the keys of their delivery marks."""

    async def order_created(session: AsyncSession, received: ReceivedEvent[OrderCreated]) -> None:
        await _mark(session, business, received.event.created_at, received)

    async def order_status(
        session: AsyncSession, received: ReceivedEvent[OrderStatusChanged]
    ) -> None:
        await _mark(session, business, received.event.created_at, received)

    async def order_deleted(session: AsyncSession, received: ReceivedEvent[OrderDeleted]) -> None:
        await _mark(session, business, received.event.created_at, received)

    async def price_list(session: AsyncSession, received: ReceivedEvent[PriceListUpdated]) -> None:
        await mark_pending(session, business.date_of(received.occurred_at), received.occurred_at)

    async def price_changed(session: AsyncSession, received: ReceivedEvent[PriceChanged]) -> None:
        await mark_pending(session, business.date_of(received.occurred_at), received.occurred_at)

    async def stock_changed(session: AsyncSession, received: ReceivedEvent[StockChanged]) -> None:
        await mark_pending(session, business.date_of(received.occurred_at), received.occurred_at)

    async def sale_recorded(session: AsyncSession, received: ReceivedEvent[SaleRecorded]) -> None:
        moment = received.event.occurred_at or received.occurred_at
        await mark_pending(session, business.date_of(moment), received.occurred_at)

    async def sale_deleted(session: AsyncSession, received: ReceivedEvent[SaleDeleted]) -> None:
        await mark_pending(
            session, business.date_of(received.event.occurred_at), received.occurred_at
        )

    return tuple(
        _subscription(consumer, event, handler)
        for consumer, event, handler in (
            ("analytics.order_created", OrderCreated, order_created),
            ("analytics.order_status", OrderStatusChanged, order_status),
            ("analytics.order_deleted", OrderDeleted, order_deleted),
            ("analytics.price_list", PriceListUpdated, price_list),
            ("analytics.price_changed", PriceChanged, price_changed),
            ("analytics.stock_changed", StockChanged, stock_changed),
            ("analytics.sale_recorded", SaleRecorded, sale_recorded),
            ("analytics.sale_deleted", SaleDeleted, sale_deleted),
        )
    )


def _subscription[E: DomainEvent](
    consumer: str,
    event: type[E],
    handler: EventHandler[E],
) -> EventSubscription[E]:
    """One consumer of a source event, all on the default queue with the same deadline."""
    return EventSubscription(
        consumer=consumer,
        event=event,
        queue=TaskQueue.DEFAULT,
        deadline=DEADLINE,
        handle=handler,
    )


async def _mark(
    session: AsyncSession,
    business: BusinessCalendar,
    created_at: datetime | None,
    received: ReceivedEvent[Any],
) -> None:
    moment = received.occurred_at if created_at is None else created_at
    await mark_pending(session, business.date_of(moment), received.occurred_at)
