"""Turning another slice's event into pending webhook deliveries (G5.5).

The handler runs in the event's transaction: the delivery rows commit with the delivery
mark, so a redelivered event creates nothing. The dispatcher later queues the signed
attempts; no external call happens here.
"""

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.subscriptions import EventSubscription, ReceivedEvent
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.api_access.domain.keys import WebhookEvent
from gorbusha.features.api_access.infrastructure.records import (
    WebhookDeliveryRecord,
    WebhookEndpointRecord,
)
from gorbusha.features.catalog.contracts.events import (
    PriceChanged,
    PriceListUpdated,
    StockChanged,
)
from gorbusha.features.catalog.contracts.open import OPEN_CATALOG
from gorbusha.features.orders.contracts.events import OrderCreated, OrderStatusChanged
from gorbusha.features.orders.contracts.open import OPEN_ORDERS
from gorbusha.features.sales.contracts.events import SaleRecorded
from gorbusha.features.sales.contracts.open import OPEN_SALES

DEADLINE = timedelta(seconds=30)


class WebhookEvents:
    """The six event consumers that fan an event out to matching endpoints."""

    def __init__(self, ports: PortDirectory) -> None:
        self._ports = ports

    async def price_changed(
        self, session: AsyncSession, received: ReceivedEvent[PriceChanged]
    ) -> None:
        event = received.event
        sku = await self._ports.get(OPEN_CATALOG).sku_of(session, event.org_id, event.product_id)
        await self._fan(
            session,
            event.org_id,
            WebhookEvent.PRICE_CHANGED,
            received,
            {
                "supplier_id": str(event.org_id),
                "sku": sku or "",
                "price": _money(event.new_sale),
                "old_price": None if event.old_sale is None else _money(event.old_sale),
            },
        )

    async def stock_changed(
        self, session: AsyncSession, received: ReceivedEvent[StockChanged]
    ) -> None:
        event = received.event
        sku = await self._ports.get(OPEN_CATALOG).sku_of(session, event.org_id, event.product_id)
        await self._fan(
            session,
            event.org_id,
            WebhookEvent.STOCK_CHANGED,
            received,
            {
                "supplier_id": str(event.org_id),
                "sku": sku or "",
                "stock": event.stock,
            },
        )

    async def price_list(
        self, session: AsyncSession, received: ReceivedEvent[PriceListUpdated]
    ) -> None:
        event = received.event
        await self._fan(
            session,
            event.org_id,
            WebhookEvent.PRICE_LIST_UPDATED,
            received,
            {
                "supplier_id": str(event.org_id),
                "price_list_id": str(event.price_list_id),
                "status": event.status,
                "items_count": event.items_count,
            },
        )

    async def order_created(
        self, session: AsyncSession, received: ReceivedEvent[OrderCreated]
    ) -> None:
        event = received.event
        order = await self._ports.get(OPEN_ORDERS).get(
            session, event.store_org_id, "store", event.order_id
        )
        payload = {
            "order_id": str(event.order_id),
            "number": "" if order is None else order.number,
            "store_id": str(event.store_org_id),
            "supplier_id": str(event.supplier_org_id),
            "total": "0" if order is None else _money(order.total),
            "currency": "RUB" if order is None else order.currency,
        }
        await self._both(session, event.store_org_id, event.supplier_org_id, received, payload)

    async def order_status(
        self, session: AsyncSession, received: ReceivedEvent[OrderStatusChanged]
    ) -> None:
        event = received.event
        order = await self._ports.get(OPEN_ORDERS).get(
            session, event.store_org_id, "store", event.order_id
        )
        payload = {
            "order_id": str(event.order_id),
            "number": "" if order is None else order.number,
            "status": event.to_status,
            "previous_status": event.from_status,
            "total": "0" if order is None else _money(order.total),
            "currency": "RUB" if order is None else order.currency,
        }
        await self._both(session, event.store_org_id, event.supplier_org_id, received, payload)

    async def sale_recorded(
        self, session: AsyncSession, received: ReceivedEvent[SaleRecorded]
    ) -> None:
        event = received.event
        sale = await self._ports.get(OPEN_SALES).get(session, event.store_org_id, event.sale_id)
        await self._fan(
            session,
            event.store_org_id,
            WebhookEvent.SALE_RECORDED,
            received,
            {
                "sale_id": str(event.sale_id),
                "number": "" if sale is None else sale.number,
                "store_id": str(event.store_org_id),
                "channel": event.channel,
                "total": _money(event.total),
                "status": event.status,
            },
        )

    async def _both(
        self,
        session: AsyncSession,
        first: UUID,
        second: UUID,
        received: ReceivedEvent[Any],
        payload: Mapping[str, object],
    ) -> None:
        for account_id in (first, second):
            await self._fan(
                session,
                account_id,
                _name_of(received),
                received,
                payload,
            )

    async def _fan(
        self,
        session: AsyncSession,
        account_id: UUID,
        event: WebhookEvent,
        received: ReceivedEvent[Any],
        payload: Mapping[str, object],
    ) -> None:
        endpoints = list(
            await session.scalars(
                select(WebhookEndpointRecord).where(
                    WebhookEndpointRecord.account_id == account_id,
                    WebhookEndpointRecord.enabled.is_(True),
                    WebhookEndpointRecord.events.contains([event.value]),
                )
            )
        )
        for endpoint in endpoints:
            session.add(
                WebhookDeliveryRecord(
                    id=new_id(),
                    account_id=account_id,
                    endpoint_id=endpoint.id,
                    event_id=received.event_id,
                    event=event.value,
                    payload={
                        **payload,
                        "at": received.occurred_at.astimezone(UTC).isoformat(),
                    },
                    at=datetime.now(UTC),
                    status="pending",
                    next_attempt_at=datetime.now(UTC),
                )
            )

    def subscriptions(self) -> tuple[EventSubscription[Any], ...]:
        return (
            EventSubscription(
                "api_access.price_changed",
                PriceChanged,
                TaskQueue.DEFAULT,
                DEADLINE,
                self.price_changed,
            ),
            EventSubscription(
                "api_access.stock_changed",
                StockChanged,
                TaskQueue.DEFAULT,
                DEADLINE,
                self.stock_changed,
            ),
            EventSubscription(
                "api_access.price_list_updated",
                PriceListUpdated,
                TaskQueue.DEFAULT,
                DEADLINE,
                self.price_list,
            ),
            EventSubscription(
                "api_access.order_created",
                OrderCreated,
                TaskQueue.DEFAULT,
                DEADLINE,
                self.order_created,
            ),
            EventSubscription(
                "api_access.order_status",
                OrderStatusChanged,
                TaskQueue.DEFAULT,
                DEADLINE,
                self.order_status,
            ),
            EventSubscription(
                "api_access.sale_recorded",
                SaleRecorded,
                TaskQueue.DEFAULT,
                DEADLINE,
                self.sale_recorded,
            ),
        )


def _money(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _name_of(received: ReceivedEvent[Any]) -> WebhookEvent:
    return {
        "orders.order.created": WebhookEvent.ORDER_CREATED,
        "orders.order.status_changed": WebhookEvent.ORDER_STATUS_CHANGED,
    }[received.event.event_type]
