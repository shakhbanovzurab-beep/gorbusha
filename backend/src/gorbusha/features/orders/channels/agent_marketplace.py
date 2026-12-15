"""The administrator's Leo reads the platform's trade (ADR 0098 LO-D6).

`marketplace.orders` lists orders of every supplier and store — filtered by either side, status
and period — with their totals; `marketplace.trade` sums the trade by supplier, by store or by
pair: orders, revenue without cancelled orders and the average order. Both read every account
through the sweep role, read only, and are the operator's alone. Orders are companies' business
records, not a person's words, so they come without an untrusted label.
"""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Final, Literal
from uuid import UUID

import sqlalchemy as sa
from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.operator import operator_only
from gorbusha.core.agent_tools.results import ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.orders.domain.orders import OrderStatus
from gorbusha.features.orders.infrastructure.records import Order, OrderItem

TOOLSET: Final = "marketplace"
CENT: Final = Decimal("0.01")
ZERO: Final = Decimal(0)
TOTAL = sa.func.coalesce(sa.func.sum(OrderItem.quantity * OrderItem.price), 0)
KEPT = Order.status != OrderStatus.CANCELLED.value
SUPPLIER = Order.supplier_org_id
STORE = Order.org_id
# По чему суммируется торговля: поставщик, магазин или их пара; имя стороны — из заказа.
SIDES: Final = {"supplier": (SUPPLIER,), "store": (STORE,), "pair": (SUPPLIER, STORE)}
NAMES: Final = {SUPPLIER.key: Order.supplier_name, STORE.key: Order.store_name}


class OrdersIn(BaseModel):
    model_config = {"extra": "forbid"}

    supplier_id: UUID | None = Field(default=None, description="Only this supplier's orders.")
    store_id: UUID | None = Field(default=None, description="Only this store's orders.")
    status: OrderStatus | None = Field(default=None, description="Only orders in this status.")
    days: int = Field(default=30, ge=1, le=3650, description="How many days back to read.")
    limit: int = Field(default=30, ge=1, le=100, description="How many newest orders to list.")


class PlacedOrder(BaseModel):
    id: UUID = Field(description="The order.")
    number: str = Field(description="Its number.")
    status: str = Field(description="Its status.")
    supplier_id: UUID = Field(description="The supplier's account.")
    supplier: str = Field(description="The supplier's name.")
    store_id: UUID = Field(description="The store's account.")
    store: str = Field(description="The store's name.")
    total: Decimal = Field(description="Its total, RUB.")
    created_at: datetime = Field(description="When it was placed.")


class OrdersOut(BaseModel):
    orders: list[PlacedOrder] = Field(description="Newest first.")
    count: int = Field(description="Orders matching, all of them.")
    revenue: Decimal = Field(description="Total of the matching orders not cancelled, RUB.")


class TradeIn(BaseModel):
    model_config = {"extra": "forbid"}

    by: Literal["supplier", "store", "pair"] = Field(
        default="supplier", description="Sum by supplier, by store, or by supplier and store."
    )
    supplier_id: UUID | None = Field(default=None, description="Only this supplier's trade.")
    store_id: UUID | None = Field(default=None, description="Only this store's trade.")
    days: int = Field(default=30, ge=1, le=3650, description="How many days back to sum.")
    limit: int = Field(default=30, ge=1, le=200, description="How many rows, largest first.")


class TradeRow(BaseModel):
    supplier_id: UUID | None = Field(description="The supplier, when summed by it.")
    supplier: str | None = Field(description="Its name.")
    store_id: UUID | None = Field(description="The store, when summed by it.")
    store: str | None = Field(description="Its name.")
    orders: int = Field(description="Orders not cancelled.")
    revenue: Decimal = Field(description="Their total, RUB.")
    average: Decimal = Field(description="The average order, RUB.")
    cancelled: int = Field(description="Orders cancelled.")


class TradeOut(BaseModel):
    rows: list[TradeRow] = Field(description="Largest revenue first.")
    revenue: Decimal = Field(description="The revenue of every row, RUB.")


MARKET_ORDERS: Final = ToolSpec(
    name=f"{TOOLSET}.orders", toolset=TOOLSET,
    description=(
        "List orders across the whole platform — any supplier, any store — by side, status "
        "and period, with each order's total, how many match and their revenue."
    ),
    input=OrdersIn, output=OrdersOut, effect=ToolEffect.READ, result_budget=6_000,
    timeout=timedelta(seconds=20), operator=True, mcp=False,
)  # fmt: skip
MARKET_TRADE: Final = ToolSpec(
    name=f"{TOOLSET}.trade", toolset=TOOLSET,
    description=(
        "Sum the platform's trade over a period by supplier, by store or by supplier and "
        "store: orders, revenue without cancelled orders, average order and cancellations."
    ),
    input=TradeIn, output=TradeOut, effect=ToolEffect.READ, result_budget=6_000,
    timeout=timedelta(seconds=20), step_detail="by", operator=True, mcp=False,
)  # fmt: skip
MARKETPLACE_ORDER_TOOLS: Final = (MARKET_ORDERS, MARKET_TRADE)


def _within(
    days: int, supplier_id: UUID | None, store_id: UUID | None
) -> list[sa.ColumnElement[bool]]:
    since = datetime.now(UTC) - timedelta(days=days)
    where: list[sa.ColumnElement[bool]] = [Order.created_at >= since]
    if supplier_id is not None:
        where.append(Order.supplier_org_id == supplier_id)
    if store_id is not None:
        where.append(Order.org_id == store_id)
    return where


def _money(value: object) -> Decimal:
    return Decimal(str(value or 0)).quantize(CENT)


class _Marketplace:
    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    async def orders(self, arguments: OrdersIn, context: ToolContext) -> ToolResult[OrdersOut]:
        del context
        where = _within(arguments.days, arguments.supplier_id, arguments.store_id)
        if arguments.status is not None:
            where.append(Order.status == arguments.status.value)
        totals = (
            sa.select(OrderItem.order_id, TOTAL.label("total"))
            .group_by(OrderItem.order_id)
            .subquery()
        )
        total = sa.func.coalesce(totals.c.total, 0)
        listed = (
            sa.select(Order, total)
            .outerjoin(totals, totals.c.order_id == Order.id)
            .where(*where)
            .order_by(Order.created_at.desc(), Order.id.desc())
            .limit(arguments.limit)
        )
        summary = (
            sa.select(
                sa.func.count(),
                sa.func.coalesce(sa.func.sum(sa.case((KEPT, total), else_=0)), 0),
            )
            .select_from(Order)
            .outerjoin(totals, totals.c.order_id == Order.id)
            .where(*where)
        )
        async with self._transactions.begin(
            TenancyScope(), read_only=True, sweep=True, repeatable=True
        ) as session:
            rows = (await session.execute(listed)).all()
            count, revenue = (await session.execute(summary)).one()
        return ToolResult(
            OrdersOut(
                orders=[
                    PlacedOrder(
                        id=order.id,
                        number=order.number,
                        status=order.status,
                        supplier_id=order.supplier_org_id,
                        supplier=order.supplier_name,
                        store_id=order.org_id,
                        store=order.store_name,
                        total=_money(value),
                        created_at=order.created_at,
                    )
                    for order, value in rows
                ],
                count=count,
                revenue=_money(revenue),
            )
        )

    async def trade(self, arguments: TradeIn, context: ToolContext) -> ToolResult[TradeOut]:
        del context
        sides = SIDES[arguments.by]
        keys = [column for side in sides for column in (side, sa.func.max(NAMES[side.key]))]
        revenue = sa.func.coalesce(
            sa.func.sum(sa.case((KEPT, OrderItem.quantity * OrderItem.price), else_=0)), 0
        )
        kept = sa.func.count(sa.distinct(sa.case((KEPT, Order.id))))
        cancelled = sa.func.count(sa.distinct(sa.case((sa.not_(KEPT), Order.id))))
        statement = (
            sa.select(*keys, kept, revenue, cancelled)
            .select_from(Order)
            .outerjoin(OrderItem, OrderItem.order_id == Order.id)
            .where(*_within(arguments.days, arguments.supplier_id, arguments.store_id))
            .group_by(*sides)
            .order_by(revenue.desc())
            .limit(arguments.limit)
        )
        async with self._transactions.begin(TenancyScope(), read_only=True, sweep=True) as session:
            rows = (await session.execute(statement)).all()
        found = [self._row(arguments.by, tuple(row)) for row in rows]
        return ToolResult(TradeOut(rows=found, revenue=sum((r.revenue for r in found), ZERO)))

    @staticmethod
    def _row(by: str, values: tuple[object, ...]) -> TradeRow:
        *names, orders, revenue, cancelled = values
        supplier = names[:2] if by in {"supplier", "pair"} else [None, None]
        store = names[-2:] if by in {"store", "pair"} else [None, None]
        count = int(str(orders))
        money = _money(revenue)
        return TradeRow(
            supplier_id=_uuid(supplier[0]), supplier=_name(supplier[1]),
            store_id=_uuid(store[0]), store=_name(store[1]), orders=count, revenue=money,
            average=(money / count).quantize(CENT) if count else ZERO,
            cancelled=int(str(cancelled)),
        )  # fmt: skip


def _uuid(value: object) -> UUID | None:
    return value if isinstance(value, UUID) else None


def _name(value: object) -> str | None:
    return None if value is None else str(value)


def marketplace_order_tools(transactions: Transactions) -> tuple[AgentTool, ...]:
    """The operator's reads of the platform's orders and trade."""
    bound = _Marketplace(transactions)
    return (
        ReadTool(MARKET_ORDERS, operator_only(bound.orders)),
        ReadTool(MARKET_TRADE, operator_only(bound.trade)),
    )
