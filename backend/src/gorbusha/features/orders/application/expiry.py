"""Expire sent orders whose reservation has waited too long (G2.6)."""

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from uuid import UUID

import structlog
from sqlalchemy import select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.contracts.market import MARKET_STOCK
from gorbusha.features.orders.application.realtime import OrderStatusChange, OrderTopics
from gorbusha.features.orders.contracts.events import OrderStatusChanged
from gorbusha.features.orders.domain.orders import ActorSide, OrderStatus, ReservationState
from gorbusha.features.orders.infrastructure.records import Order, OrderEvent, OrderReservation

TTL = timedelta(days=7)
BATCH = 100
log = structlog.stdlib.get_logger(__name__)


class ExpireReservations:
    """Cancels stale `sent` orders and returns their stock."""

    def __init__(
        self,
        transactions: Transactions,
        ports: PortDirectory,
        outbox: EventOutbox,
        topics: OrderTopics | None = None,
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._outbox = outbox
        self._topics = topics

    async def run(self) -> int:
        """Release every stale order's reservation; how many orders were cancelled."""
        cutoff = datetime.now(UTC) - TTL
        async with self._transactions.begin(TenancyScope(), read_only=True, sweep=True) as session:
            rows = list(
                await session.scalars(
                    select(Order)
                    .where(Order.status == OrderStatus.SENT, Order.created_at < cutoff)
                    .order_by(Order.created_at)
                    .limit(BATCH)
                )
            )
        expired = 0
        for row in rows:
            try:
                if await self._expire(row):
                    expired += 1
            except Exception:
                log.exception("Срок резерва заказа не истёк", order_id=str(row.id))
        return expired

    async def _expire(self, row: Order) -> bool:
        async with self._transactions.begin(
            TenancyScope(org_id=row.org_id), read_only=True
        ) as session:
            reservations = list(
                await session.scalars(
                    select(OrderReservation).where(
                        OrderReservation.order_id == row.id,
                        OrderReservation.state == ReservationState.HELD.value,
                    )
                )
            )
        if not reservations:
            return False
        market = self._ports.get(MARKET_STOCK)
        for supplier_id, lines in _lines_by_supplier(reservations).items():
            await market.release(supplier_id, lines)
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=row.org_id)) as session:
            order = await session.get(Order, row.id, with_for_update=True)
            if order is None or order.status != OrderStatus.SENT:
                return False
            order.status = OrderStatus.CANCELLED
            order.updated_at = now
            held = list(
                await session.scalars(
                    select(OrderReservation).where(
                        OrderReservation.order_id == order.id,
                        OrderReservation.state == ReservationState.HELD.value,
                    )
                )
            )
            for reservation in held:
                reservation.state = ReservationState.RELEASED
                reservation.updated_at = now
            session.add(
                OrderEvent(
                    id=new_id(),
                    order_id=order.id,
                    org_id=order.org_id,
                    supplier_org_id=order.supplier_org_id,
                    from_status=OrderStatus.SENT,
                    to_status=OrderStatus.CANCELLED,
                    actor_user_id=None,
                    actor_side=ActorSide.SYSTEM,
                    note="reservation expired",
                    created_at=now,
                )
            )
            await self._outbox.add(
                session,
                OrderStatusChanged(
                    order_id=order.id,
                    store_org_id=order.org_id,
                    supplier_org_id=order.supplier_org_id,
                    from_status=OrderStatus.SENT.value,
                    to_status=OrderStatus.CANCELLED.value,
                    actor_side=ActorSide.SYSTEM.value,
                    created_at=order.created_at,
                ),
            )
            change = OrderStatusChange(
                order_id=order.id,
                store_org_id=order.org_id,
                supplier_org_id=order.supplier_org_id,
                status=OrderStatus.CANCELLED.value,
                payment=order.payment,
            )
        if self._topics is not None:
            await self._topics.status_changed(change)
        return True


def _lines_by_supplier(
    reservations: list[OrderReservation],
) -> Mapping[UUID, dict[UUID, int]]:
    groups: dict[UUID, dict[UUID, int]] = {}
    for reservation in reservations:
        groups.setdefault(reservation.supplier_org_id, {})[reservation.product_id] = (
            reservation.quantity
        )
    return groups
