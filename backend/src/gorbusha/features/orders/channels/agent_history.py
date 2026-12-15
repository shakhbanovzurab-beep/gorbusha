"""Leo's `orders.store_history`: a supplier's trade with one store (ADR 0098).

How often the store buys from this supplier, for how much, what and how recently — the
orders, their statuses and totals, the revenue without cancelled orders, the average order,
the days since the last one and the products it buys most. Only the supplier's own orders
with that store are read, under the supplier's row-level security.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Final
from uuid import UUID

import sqlalchemy as sa
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.orders.domain.orders import OrderStatus
from gorbusha.features.orders.infrastructure.records import Order, OrderItem
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind

RECENT: Final = 10
TOP: Final = 10
CENT: Final = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class _Placed:
    """One order of the supplier with the store."""

    id: UUID
    number: str
    status: str
    created_at: datetime
    store: str


class HistoryArgs(BaseModel):
    """Which store, over how long."""

    model_config = {"extra": "forbid"}

    store_id: UUID = Field(description="The store's id, from stores.list.")
    days: int = Field(default=365, ge=1, le=3650, description="How many days back to read.")


class RecentOrder(BaseModel):
    number: str = Field(description="The order's number.")
    status: str = Field(description="Its status.")
    total: Decimal = Field(description="Its total.")
    created_at: datetime = Field(description="When it was placed.")


class BoughtProduct(BaseModel):
    name: str = Field(description="The product's name.")
    units: int = Field(description="Units bought, cancelled orders left out.")
    revenue: Decimal = Field(description="What they paid for it.")


class StoreHistory(BaseModel):
    """The supplier's trade with the store."""

    store: str | None = Field(description="The store's name; null when it never ordered.")
    orders: int = Field(description="Orders in the window.")
    by_status: dict[str, int] = Field(description="Orders per status.")
    revenue: Decimal = Field(description="Total of the orders not cancelled.")
    average_order: Decimal | None = Field(description="Revenue per order not cancelled.")
    first_at: datetime | None = Field(description="The first order in the window.")
    last_at: datetime | None = Field(description="The latest order.")
    days_since_last: int | None = Field(description="Days since the latest order.")
    top_products: list[BoughtProduct] = Field(description="What it buys most, by revenue.")
    recent: list[RecentOrder] = Field(description="The latest orders, newest first.")


HISTORY: Final = ToolSpec(
    name="orders.store_history",
    toolset="orders",
    description=(
        "Read a supplier's trade with one store: its orders, statuses and totals, the revenue "
        "without cancelled orders, the average order, the first and latest order, the days "
        "since it last bought and the products it buys most. Use it to know a store before "
        "writing to it or to find who stopped buying."
    ),
    input=HistoryArgs,
    output=StoreHistory,
    effect=ToolEffect.READ,
    result_budget=3_000,
    timeout=timedelta(seconds=10),
)


def history_tool(
    transactions: Transactions, ports: PortDirectory
) -> ReadTool[HistoryArgs, StoreHistory]:
    """The bound store history of Leo's `orders` toolset, for a supplier."""

    async def history(arguments: HistoryArgs, context: ToolContext) -> ToolResult[StoreHistory]:
        supplier = context.scope.org_id
        if supplier is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        scope = TenancyScope(org_id=supplier)
        async with transactions.begin(scope, read_only=True) as session:
            facts = await ports.get(ACCOUNT_READER).account(session, supplier)
            if facts is None or facts.kind is not AccountKind.SUPPLIER:
                return ToolResult.failed(ToolErrorCode.FORBIDDEN)
            since = datetime.now(UTC) - timedelta(days=arguments.days)
            statement = (
                sa.select(Order.id, Order.number, Order.status, Order.created_at, Order.store_name)
                .where(
                    Order.supplier_org_id == supplier,
                    Order.org_id == arguments.store_id,
                    Order.created_at >= since,
                )
                .order_by(Order.created_at.desc())
            )
            orders = [_Placed(*row) for row in await session.execute(statement)]
            totals = await _totals(session, [order.id for order in orders])
            kept = [o.id for o in orders if o.status != OrderStatus.CANCELLED.value]
            top = await _top(session, kept)
        return ToolResult(_history(orders, totals, kept, top))

    return ReadTool(HISTORY, history)


async def _totals(session: AsyncSession, ids: list[UUID]) -> dict[UUID, Decimal]:
    if not ids:
        return {}
    rows = await session.execute(
        sa.select(OrderItem.order_id, sa.func.sum(OrderItem.price * OrderItem.quantity))
        .where(OrderItem.order_id.in_(ids))
        .group_by(OrderItem.order_id)
    )
    return {row[0]: Decimal(row[1] or 0) for row in rows}


async def _top(session: AsyncSession, ids: list[UUID]) -> list[BoughtProduct]:
    if not ids:
        return []
    revenue = sa.func.sum(OrderItem.price * OrderItem.quantity)
    rows = await session.execute(
        sa.select(OrderItem.name, sa.func.sum(OrderItem.quantity), revenue)
        .where(OrderItem.order_id.in_(ids))
        .group_by(OrderItem.name)
        .order_by(revenue.desc())
        .limit(TOP)
    )
    return [
        BoughtProduct(name=row[0], units=int(row[1]), revenue=Decimal(row[2]).quantize(CENT))
        for row in rows
    ]


def _history(
    orders: list[_Placed],
    totals: dict[UUID, Decimal],
    kept: list[UUID],
    top: list[BoughtProduct],
) -> StoreHistory:
    by_status: dict[str, int] = {}
    for order in orders:
        by_status[order.status] = by_status.get(order.status, 0) + 1
    revenue = sum((totals.get(order, Decimal(0)) for order in kept), Decimal(0)).quantize(CENT)
    last = orders[0].created_at if orders else None
    return StoreHistory(
        store=orders[0].store if orders else None,
        orders=len(orders),
        by_status=by_status,
        revenue=revenue,
        average_order=(revenue / len(kept)).quantize(CENT) if kept else None,
        first_at=orders[-1].created_at if orders else None,
        last_at=last,
        days_since_last=(datetime.now(UTC) - last).days if last else None,
        top_products=top,
        recent=[
            RecentOrder(
                number=order.number, status=order.status,
                total=totals.get(order.id, Decimal(0)).quantize(CENT),
                created_at=order.created_at,
            )
            for order in orders[:RECENT]
        ],
    )  # fmt: skip
