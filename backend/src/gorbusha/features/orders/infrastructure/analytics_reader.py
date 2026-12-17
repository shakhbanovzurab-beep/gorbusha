"""Orders and drafts read by the analytics projection (G6.1)."""

from collections.abc import Collection, Mapping
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.orders.contracts.analytics import (
    OrderLineSnapshot,
    OrdersAnalytics,
    OrderSnapshot,
)
from gorbusha.features.orders.infrastructure.records import Order, OrderDraft, OrderItem


class OrdersAnalyticsReader(OrdersAnalytics):
    """Reads the database; the sweep transaction sees every account."""

    async def created_between(
        self, session: AsyncSession, start: datetime, end: datetime
    ) -> tuple[OrderSnapshot, ...]:
        rows = (
            await session.execute(
                select(Order, OrderItem)
                .outerjoin(OrderItem, OrderItem.order_id == Order.id)
                .where(Order.created_at >= start, Order.created_at < end)
                .order_by(Order.created_at, Order.id, OrderItem.created_at, OrderItem.id)
            )
        ).all()
        grouped: dict[UUID, tuple[Order, list[OrderLineSnapshot]]] = {}
        for order, item in rows:
            _, lines = grouped.setdefault(order.id, (order, []))
            if item is not None:
                lines.append(
                    OrderLineSnapshot(
                        product_id=item.product_id,
                        name=item.name,
                        sku=item.sku,
                        quantity=item.quantity,
                        price=item.price,
                        cost=item.cost,
                    )
                )
        return tuple(
            OrderSnapshot(
                id=order.id,
                number=order.number,
                store_org_id=order.org_id,
                supplier_org_id=order.supplier_org_id,
                store_name=order.store_name,
                supplier_name=order.supplier_name,
                status=order.status,
                created_at=order.created_at,
                items=tuple(lines),
                store_deleted=order.store_deleted_at is not None,
                supplier_deleted=order.supplier_deleted_at is not None,
            )
            for order, lines in grouped.values()
        )

    async def purchased_units(
        self,
        session: AsyncSession,
        store_id: UUID,
        start: datetime,
        end: datetime,
    ) -> int:
        total = await session.scalar(
            select(func.coalesce(func.sum(OrderItem.quantity), 0))
            .join(Order, Order.id == OrderItem.order_id)
            .where(
                Order.org_id == store_id,
                Order.supplier_org_id != store_id,
                Order.status != "cancelled",
                Order.created_at >= start,
                Order.created_at < end,
            )
        )
        return int(total or 0)

    async def status_counts(
        self, session: AsyncSession, account_ids: Collection[UUID], *, as_supplier: bool
    ) -> Mapping[UUID, Mapping[str, int]]:
        if not account_ids:
            return {}
        column = Order.supplier_org_id if as_supplier else Order.org_id
        visible = (
            Order.supplier_deleted_at.is_(None) if as_supplier else Order.store_deleted_at.is_(None)
        )
        rows = await session.execute(
            select(column, Order.status, func.count())
            .where(column.in_(list(account_ids)), visible)
            .group_by(column, Order.status)
        )
        found: dict[UUID, dict[str, int]] = {}
        for account_id, status, count in rows:
            found.setdefault(account_id, {})[status] = count
        return found

    async def draft_counts(
        self, session: AsyncSession, store_ids: Collection[UUID]
    ) -> Mapping[UUID, int]:
        if not store_ids:
            return {}
        rows = await session.execute(
            select(OrderDraft.org_id, func.count())
            .where(OrderDraft.org_id.in_(list(store_ids)), OrderDraft.status == "open")
            .group_by(OrderDraft.org_id)
        )
        return {store_id: count for store_id, count in rows}


ORDERS_ANALYTICS_READER = OrdersAnalyticsReader()
