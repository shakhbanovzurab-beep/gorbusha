"""Bulk status changes and deletion of orders on either side (G2.4)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import ColumnElement, and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.contracts.market import MARKET_STOCK
from gorbusha.features.orders.application.context import ActorContext
from gorbusha.features.orders.application.held_stock import SETTLED, held_reservations, settle_stock
from gorbusha.features.orders.application.realtime import OrderStatusChange, OrderTopics
from gorbusha.features.orders.contracts.events import OrderDeleted, OrderStatusChanged
from gorbusha.features.orders.contracts.inventory import PURCHASE_REMOVALS
from gorbusha.features.orders.domain.orders import ActorSide, OrderStatus, allows
from gorbusha.features.orders.infrastructure.inventory_reader import STORE_PURCHASES_READER
from gorbusha.features.orders.infrastructure.records import Order, OrderEvent
from gorbusha.features.workspaces.contracts import AccountKind


@dataclass(frozen=True, slots=True)
class BulkOrderTransition:
    """How many found orders changed status and how many were left alone."""

    updated: int
    skipped: int


@dataclass(frozen=True, slots=True)
class _MoveContext:
    """The transaction, ports and actor one bulk transition runs with."""

    session: AsyncSession
    ports: PortDirectory
    outbox: EventOutbox
    user_id: UUID
    side: ActorSide


class OrderBulk:
    """Deletes orders and moves several at once for one side."""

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

    async def delete(
        self,
        actor: ActorContext,
        order_ids: tuple[UUID, ...],
        *,
        strict: bool = False,
    ) -> int:
        """Hide the caller's orders from its side; the other side keeps the order."""
        ids = tuple(dict.fromkeys(order_ids))
        if not ids:
            return 0
        side = _side(actor.kind)
        async with self._transactions.begin(TenancyScope(actor.user_id, actor.org_id)) as session:
            orders = list(
                await session.scalars(
                    select(Order)
                    .where(Order.id.in_(ids), _owned_by(actor))
                    .order_by(Order.id)
                    .with_for_update()
                )
            )
            if strict and not orders:
                raise AppError("order_not_found", HTTPStatus.NOT_FOUND)
            for order in orders:
                if side is ActorSide.SUPPLIER:
                    order.supplier_deleted_at = func.now()
                else:
                    order.store_deleted_at = func.now()
                await self._outbox.add(
                    session,
                    OrderDeleted(
                        order_id=order.id,
                        store_org_id=order.org_id,
                        supplier_org_id=order.supplier_org_id,
                        actor_side=side.value,
                        created_at=order.created_at,
                    ),
                )
            await session.flush()
            if side is ActorSide.STORE:
                await self._tell_removed(session, orders)
            return len(orders)

    async def _tell_removed(self, session: AsyncSession, orders: Sequence[Order]) -> None:
        """Tell the slices that count purchases while the store still sees the orders' lines."""
        for removals in self._ports.all(PURCHASE_REMOVALS):
            for order in orders:
                lines = await STORE_PURCHASES_READER.order_lines(session, order.org_id, order.id)
                await removals.order_removed(session, order.org_id, lines)

    async def transition(
        self,
        actor: ActorContext,
        order_ids: tuple[UUID, ...],
        target: str,
    ) -> BulkOrderTransition:
        """Move every allowed order to the target status and skip the rest."""
        try:
            wanted = OrderStatus(target)
        except ValueError as error:
            raise AppError("order_status_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
        ids = tuple(dict.fromkeys(order_ids))
        if not ids:
            return BulkOrderTransition(0, 0)
        side = _side(actor.kind)
        changes: list[OrderStatusChange] = []
        async with self._transactions.begin(TenancyScope(actor.user_id, actor.org_id)) as session:
            context = _MoveContext(session, self._ports, self._outbox, actor.user_id, side)
            orders = list(
                await session.scalars(
                    select(Order)
                    .where(Order.id.in_(ids), _owned_by(actor))
                    .order_by(Order.id)
                    .with_for_update()
                )
            )
            moving = [order for order in orders if allows(OrderStatus(order.status), wanted, side)]
            await _settle(context, moving, wanted)
            for order in moving:
                await _move(context, order, OrderStatus(order.status), wanted)
                changes.append(
                    OrderStatusChange(
                        order_id=order.id,
                        store_org_id=order.org_id,
                        supplier_org_id=order.supplier_org_id,
                        status=wanted.value,
                        payment=order.payment,
                    )
                )
            await session.flush()
        if self._topics is not None:
            await self._topics.statuses_changed(changes)
        return BulkOrderTransition(len(moving), len(orders) - len(moving))


async def _settle(context: _MoveContext, orders: list[Order], wanted: OrderStatus) -> None:
    """Move the held stock of all these orders at once and close their reservations."""
    state = SETTLED.get(wanted)
    if state is None or not orders:
        return
    reservations = await held_reservations(context.session, [order.id for order in orders])
    await settle_stock(context.session, context.ports.get(MARKET_STOCK), reservations, wanted)
    now = datetime.now(UTC)
    for reservation in reservations:
        reservation.state = state
        reservation.updated_at = now


async def _move(
    context: _MoveContext,
    order: Order,
    current: OrderStatus,
    wanted: OrderStatus,
) -> None:
    now = datetime.now(UTC)
    order.status = wanted
    order.updated_at = now
    if wanted is OrderStatus.DELIVERED:
        order.payment = "paid"
    context.session.add(
        OrderEvent(
            id=new_id(),
            order_id=order.id,
            org_id=order.org_id,
            supplier_org_id=order.supplier_org_id,
            from_status=current,
            to_status=wanted,
            actor_user_id=context.user_id,
            actor_side=context.side,
            note="",
            created_at=now,
        )
    )
    await context.outbox.add(
        context.session,
        OrderStatusChanged(
            order_id=order.id,
            store_org_id=order.org_id,
            supplier_org_id=order.supplier_org_id,
            from_status=current.value,
            to_status=wanted.value,
            actor_side=context.side.value,
            created_at=order.created_at,
        ),
    )


def _side(kind: AccountKind) -> ActorSide:
    return ActorSide.SUPPLIER if kind is AccountKind.SUPPLIER else ActorSide.STORE


def _owned_by(actor: ActorContext) -> ColumnElement[bool]:
    if actor.kind is AccountKind.SUPPLIER:
        return and_(
            Order.supplier_org_id == actor.org_id,
            Order.supplier_deleted_at.is_(None),
        )
    return and_(
        Order.org_id == actor.org_id,
        Order.store_deleted_at.is_(None),
    )
