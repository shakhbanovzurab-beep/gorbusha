"""Order projections and status transitions for both sides (G2.4)."""

from collections.abc import Mapping
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import ColumnElement, exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.search import search_condition, term_condition
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.contracts.market import MARKET_STOCK
from gorbusha.features.orders.application.bulk_orders import BulkOrderTransition, OrderBulk
from gorbusha.features.orders.application.context import ActorContext
from gorbusha.features.orders.application.facts import (
    OrderFacts,
    live_orders,
    order_facts,
    order_facts_many,
)
from gorbusha.features.orders.application.realtime import OrderStatusChange, OrderTopics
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
    OrderItem,
    OrderReservation,
)
from gorbusha.features.workspaces.contracts import AccountKind


class OrdersView:
    """The list, detail and transitions of one side's orders."""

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
        self._bulk = OrderBulk(transactions, ports, outbox, topics)

    async def list_orders(
        self, actor: ActorContext, *, status: str | None = None, text: str | None = None
    ) -> tuple[OrderFacts, ...]:
        """The account's orders, newest first; a store and a supplier see the same rows."""
        async with self._transactions.begin(
            TenancyScope(org_id=actor.org_id), read_only=True
        ) as session:
            statement = select(Order).where(
                Order.org_id == actor.org_id
                if actor.kind is AccountKind.STORE
                else Order.supplier_org_id == actor.org_id,
                Order.store_deleted_at.is_(None)
                if actor.kind is AccountKind.STORE
                else Order.supplier_deleted_at.is_(None),
            )
            if status is not None:
                statement = statement.where(Order.status == status)
            if text:

                def match_term(term: str) -> ColumnElement[bool]:
                    items = exists(
                        select(OrderItem.id).where(
                            OrderItem.order_id == Order.id,
                            or_(
                                term_condition(OrderItem.name, term),
                                term_condition(OrderItem.sku, term),
                            ),
                        )
                    )
                    return or_(
                        term_condition(Order.number, term),
                        term_condition(Order.store_name, term),
                        term_condition(Order.supplier_name, term),
                        term_condition(Order.comment, term),
                        items,
                    )

                statement = statement.where(search_condition(text, match_term))
            rows = list(
                await session.scalars(statement.order_by(Order.created_at.desc(), Order.id))
            )
            found = await order_facts_many(session, rows)
            return await live_orders(session, found, self._ports)

    async def get(self, actor: ActorContext, order_id: UUID) -> OrderFacts:
        """One order, visible only on the account's side."""
        async with self._transactions.begin(
            TenancyScope(org_id=actor.org_id), read_only=True
        ) as session:
            facts = await order_facts(
                session, await self._order(session, actor.org_id, actor.kind, order_id)
            )
            return (await live_orders(session, [facts], self._ports))[0]

    async def transition(self, actor: ActorContext, order_id: UUID, target: str) -> OrderFacts:
        """Move an order when this side may; delivery consumes, cancellation releases."""
        try:
            wanted = OrderStatus(target)
        except ValueError as error:
            raise AppError("order_status_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
        side = ActorSide.SUPPLIER if actor.kind is AccountKind.SUPPLIER else ActorSide.STORE
        async with self._transactions.begin(TenancyScope(actor.user_id, actor.org_id)) as session:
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
                await self._consume(reservations, session)
            if wanted is OrderStatus.CANCELLED:
                await self._release(reservations, session)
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
            found = (await live_orders(session, [facts], self._ports))[0]
        if self._topics is not None:
            await self._topics.status_changed(
                OrderStatusChange(
                    order_id=found.id,
                    store_org_id=found.store_id,
                    supplier_org_id=found.supplier_id,
                    status=found.status,
                    payment=found.payment,
                )
            )
        return found

    async def delete(self, actor: ActorContext, order_id: UUID) -> None:
        """Delete one of the account's orders and return any held stock."""
        await self._bulk.delete(actor, (order_id,), strict=True)

    async def bulk_delete(self, actor: ActorContext, order_ids: tuple[UUID, ...]) -> int:
        """Delete the found selected orders and return any held stock."""
        return await self._bulk.delete(actor, order_ids)

    async def bulk_transition(
        self, actor: ActorContext, order_ids: tuple[UUID, ...], target: str
    ) -> BulkOrderTransition:
        """Move every allowed selected order to the target status and skip the rest."""
        return await self._bulk.transition(actor, order_ids, target)

    async def _consume(self, reservations: list[OrderReservation], session: AsyncSession) -> None:
        market = self._ports.get(MARKET_STOCK)
        for supplier_id, lines in _lines_by_supplier(reservations).items():
            await market.consume(supplier_id, lines, session=session)

    async def _release(self, reservations: list[OrderReservation], session: AsyncSession) -> None:
        market = self._ports.get(MARKET_STOCK)
        for supplier_id, lines in _lines_by_supplier(reservations).items():
            await market.release(supplier_id, lines, session=session)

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
        visible = (
            Order.supplier_deleted_at.is_(None)
            if kind is AccountKind.SUPPLIER
            else Order.store_deleted_at.is_(None)
        )
        statement = select(Order).where(Order.id == order_id, side, visible)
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
