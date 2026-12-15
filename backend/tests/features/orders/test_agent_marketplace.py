"""The administrator's Leo reads the whole platform's trade (ADR 0098 LO-D6).

A store buys from two suppliers and cancels one order: the operator lists the store's orders
with their totals and the revenue without the cancelled one, and sums the trade by supplier.
A person is refused both reads, whatever offered them.
"""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.operator import PLATFORM_OPERATOR_ID
from gorbusha.core.agent_tools.results import ToolErrorCode
from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.orders.application.drafts import AddLine
from gorbusha.features.orders.channels.agent_marketplace import (
    OrdersIn,
    TradeIn,
    marketplace_order_tools,
)
from gorbusha.features.orders.domain.orders import OrderStatus
from gorbusha.features.orders.infrastructure.records import Order
from tests.features.orders.test_send import seed, services
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_url,
)
from tests.harness.run_slot import RunSlot


def context_of(user: uuid.UUID) -> ToolContext:
    return ToolContext(TenancyScope(user), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=20))


def reads(transactions: Transactions) -> tuple[ReadTool[Any, Any], ...]:
    bound = marketplace_order_tools(transactions)
    return tuple(tool for tool in bound if isinstance(tool, ReadTool))


async def test_the_operator_lists_orders_and_sums_the_trade(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    store, user, offers = await seed(db)
    drafts, sender, _ = services(db)
    (first, first_product), (second, second_product) = offers
    placed = []
    for supplier, product, quantity in ((first, first_product, 2), (second, second_product, 1),
                                        (first, first_product, 1)):  # fmt: skip
        draft = await drafts.create(store, user)
        await drafts.add_items(store, draft.id, [AddLine(supplier, product, quantity)])
        placed.append(await sender.send(store, user, draft.id))
    async with db.transactions.begin(TenancyScope(user, store)) as session:
        last = await session.get(Order, placed[-1][0].id)
        assert last is not None
        last.status = OrderStatus.CANCELLED.value
    operator = context_of(PLATFORM_OPERATOR_ID)
    # Ход Leo идёт в воркере агента: обход по всем аккаунтам — его профиль.
    shape = ProcessShape(role=ProcessRole.WORKERS)
    async with open_database_access(slot_url(run_slot), shape) as workers:
        orders, trade = reads(workers.transactions)
        listed = await orders.run(OrdersIn(store_id=store), operator)
        summed = await trade.run(TradeIn(by="supplier", store_id=store), operator)
        refused = await orders.run(OrdersIn(store_id=store), context_of(user))

    assert listed.output is not None
    assert listed.output.count == 3
    assert sorted(order.total for order in listed.output.orders) == [
        Decimal(1200),
        Decimal(1200),
        Decimal(2400),
    ]
    assert listed.output.revenue == Decimal(3600)
    assert summed.output is not None
    rows = {(row.supplier_id, row.orders, row.revenue, row.cancelled) for row in summed.output.rows}
    assert rows == {(first, 1, Decimal(2400), 1), (second, 1, Decimal(1200), 0)}
    assert summed.output.revenue == Decimal(3600)
    assert refused.error is not None
    assert refused.error.code is ToolErrorCode.FORBIDDEN
