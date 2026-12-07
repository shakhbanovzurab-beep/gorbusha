"""Order projections and status transitions for both sides (G2.4)."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.contracts.market import MARKET_STOCK
from gorbusha.features.orders.application.facts import OrderFacts, live_orders, order_facts
from gorbusha.features.orders.contracts.events import OrderStatusChanged
from gorbusha.features.orders.domain.orders import (
    ActorSide,
    OrderStatus,
    ReservationState,
    allows,
)
from gorbusha.features.orders.infrastructure.records import (
    Order,
    OrderEvent,
    OrderReservation,
)
from gorbusha.features.workspaces.contracts import AccountKind


@dataclass(frozen=True, slots=True)
class ActorContext:
    """Who acts, in which home and account."""

    home: Home
    org_id: UUID
    user_id: UUID
    kind: AccountKind


class OrdersView:
    """The list, detail and transitions of one side's orders."""

    def __init__(
        self, transactions: HomeTransactions, ports: PortDirectory, outbox: EventOutbox
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._outbox = outbox

    async def list_orders(
        self, actor: ActorContext, *, status: str | None = None, text: str | None = None
    ) -> tuple[OrderFacts, ...]:
        """The account's orders, newest first; a store and a supplier see the same rows."""
        async with self._transactions.begin(
            TenancyScope(actor.home, org_id=actor.org_id), read_only=True
        ) as session:
            statement = select(Order).where(
                Order.org_id == actor.org_id
                if actor.kind is AccountKind.STORE
                else Order.supplier_org_id == actor.org_id
            )
            if status is not None:
                statement = statement.where(Order.status == status)
            if text:
                escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                pattern = f"%{escaped}%"
                statement = statement.where(
                    or_(
                        Order.number.ilike(pattern, escape="\\"),
                        Order.store_name.ilike(pattern, escape="\\"),
                        Order.supplier_name.ilike(pattern, escape="\\"),
                        Order.comment.ilike(pattern, escape="\\"),
                    )
                )
            rows = list(
                await session.scalars(statement.order_by(Order.created_at.desc(), Order.id))
            )
            found = [await order_facts(session, row) for row in rows]
            return await live_orders(session, found, actor.home, self._ports)

    async def get(self, actor: ActorContext, order_id: UUID) -> OrderFacts:
        """One order, visible only on the account's side."""
        async with self._transactions.begin(
            TenancyScope(actor.home, org_id=actor.org_id), read_only=True
        ) as session:
            facts = await order_facts(
                session, await self._order(session, actor.org_id, actor.kind, order_id)
            )
            return (await live_orders(session, [facts], actor.home, self._ports))[0]

    async def transition(self, actor: ActorContext, order_id: UUID, target: str) -> OrderFacts:
        """Move an order when this side may; delivery consumes, cancellation releases."""
        try:
            wanted = OrderStatus(target)
        except ValueError as error:
            raise AppError("order_status_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
        side = ActorSide.SUPPLIER if actor.kind is AccountKind.SUPPLIER else ActorSide.STORE
        async with self._transactions.begin(
            TenancyScope(actor.home, actor.user_id, actor.org_id)
        ) as session:
            order = await self._order(session, actor.org_id, actor.kind, order_id, lock=True)
            current = OrderStatus(order.status)
            if not allows(current, wanted, side):
                raise AppError("order_transition_invalid", HTTPStatus.CONFLICT)
            reservations = list(
                await session.scalars(
                    select(OrderReservation).where(
                        OrderReservation.order_id == order.id,
                        OrderReservation.state == ReservationState.HELD.value,
                    )
                )
            )
            if wanted is OrderStatus.DELIVERED:
                await self._consume(actor.home, reservations)
            if wanted is OrderStatus.CANCELLED:
                await self._release(actor.home, reservations)
            order.status = wanted
            order.updated_at = datetime.now(UTC)
            if wanted is OrderStatus.DELIVERED:
                order.payment = "paid"
            if wanted in {OrderStatus.DELIVERED, OrderStatus.CANCELLED}:
                for reservation in reservations:
                    reservation.state = (
                        ReservationState.CONSUMED
                        if wanted is OrderStatus.DELIVERED
                        else ReservationState.RELEASED
                    )
                    reservation.updated_at = datetime.now(UTC)
            session.add(
                OrderEvent(
                    id=new_id(),
                    order_id=order.id,
                    org_id=order.org_id,
                    supplier_org_id=order.supplier_org_id,
                    from_status=current,
                    to_status=wanted,
                    actor_user_id=actor.user_id,
                    actor_side=side,
                    note="",
                    created_at=datetime.now(UTC),
                )
            )
            await self._outbox.add(
                session,
                OrderStatusChanged(
                    order_id=order.id,
                    store_org_id=order.org_id,
                    supplier_org_id=order.supplier_org_id,
                    from_status=current.value,
                    to_status=wanted.value,
                    actor_side=side.value,
                    created_at=order.created_at,
                ),
            )
            await session.flush()
            facts = await order_facts(session, order)
            return (await live_orders(session, [facts], actor.home, self._ports))[0]

    async def _consume(self, home: Home, reservations: list[OrderReservation]) -> None:
        market = self._ports.get(MARKET_STOCK)
        for supplier_id, lines in _lines_by_supplier(reservations).items():
            await market.consume(home, supplier_id, lines)

    async def _release(self, home: Home, reservations: list[OrderReservation]) -> None:
        market = self._ports.get(MARKET_STOCK)
        for supplier_id, lines in _lines_by_supplier(reservations).items():
            await market.release(home, supplier_id, lines)

    @staticmethod
    async def _order(
        session: AsyncSession,
        org_id: UUID,
        kind: AccountKind,
        order_id: UUID,
        *,
        lock: bool = False,
    ) -> Order:
        side = (
            Order.supplier_org_id == org_id
            if kind is AccountKind.SUPPLIER
            else Order.org_id == org_id
        )
        statement = select(Order).where(Order.id == order_id, side)
        if lock:
            statement = statement.with_for_update()
        order = await session.scalar(statement)
        if order is None:
            raise AppError("order_not_found", HTTPStatus.NOT_FOUND)
        return order


def _lines_by_supplier(
    reservations: list[OrderReservation],
) -> Mapping[UUID, dict[UUID, int]]:
    groups: dict[UUID, dict[UUID, int]] = {}
    for reservation in reservations:
        groups.setdefault(reservation.supplier_org_id, {})[reservation.product_id] = (
            reservation.quantity
        )
    return groups
