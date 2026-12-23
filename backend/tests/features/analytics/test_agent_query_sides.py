"""An order's two sides through Leo's query: each reads its own money and never the other's."""

import uuid
from decimal import Decimal

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.analytics.channels.agent_query import (
    QueryArgs,
    QueryOut,
    query_tool,
)
from gorbusha.features.orders.infrastructure.records import Order, OrderItem
from tests.features.analytics.test_agent_query import MOSCOW, context, ports, seed_store
from tests.harness.database_access import DatabaseAccess


async def order_line(
    db: DatabaseAccess, store: uuid.UUID, user: uuid.UUID, offer: tuple[uuid.UUID, uuid.UUID]
) -> None:
    supplier, product = offer
    async with db.transactions.begin(TenancyScope(user, store)) as session:
        order = Order(
            id=uuid.uuid4(),
            number=f"T-{uuid.uuid4().hex[:8]}",
            org_id=store,
            supplier_org_id=supplier,
            store_name="Store",
            supplier_name="Supplier",
            api_idempotency_key="caller-key",
        )
        session.add(order)
        await session.flush()
        session.add(
            OrderItem(
                id=uuid.uuid4(),
                order_id=order.id,
                org_id=store,
                supplier_org_id=supplier,
                product_id=product,
                name="Phone",
                quantity=2,
                price=Decimal(100),
                cost=Decimal(77),
            )
        )


async def test_an_order_shows_each_side_only_its_own_columns(db: DatabaseAccess) -> None:
    store, user, offers = await seed_store(db)
    await order_line(db, store, user, offers[0])
    tool = query_tool(db.transactions, ports(), MOSCOW)
    store_ctx, supplier_ctx = context(store, user), context(offers[0][0], uuid.uuid4())

    async def ask(sql: str, side: ToolContext) -> QueryOut:
        answer = await tool.run(QueryArgs(sql=sql), side)
        assert answer.output is not None
        return answer.output

    # Чужого столбца для запроса нет: ни по имени, ни в строке целиком, ни мимо подстановки —
    # через схему, через своё CTE с тем же именем или выход из скобок.
    for sql in (
        "SELECT cost FROM order_items",
        "SELECT count(*)::int AS n FROM order_items WHERE cost > 50",
        "SELECT price FROM order_items ORDER BY cost",
        "WITH order_items AS (SELECT * FROM order_items) SELECT cost FROM order_items",
    ):
        refused = await ask(sql, store_ctx)
        assert (refused.error, refused.error_detail) == ("unknown_column", "cost"), sql
    for sql in ("SELECT cost FROM public.order_items", "SELECT cost FROM public . order_items"):
        assert (await ask(sql, store_ctx)).error == "schema_not_allowed"
    escaped = await ask("SELECT 1) AS q, (SELECT 2 AS two", store_ctx)
    assert escaped.error == "syntax_error"
    whole = await ask("SELECT i::text AS line FROM order_items i", store_ctx)
    assert "77.00" not in str(whole.rows[0]["line"])
    assert "cost" not in (await ask("SELECT * FROM order_items", store_ctx)).rows[0]
    assert (await ask("SELECT price, quantity FROM order_items", store_ctx)).rows == [
        {"price": 100.0, "quantity": 2}
    ]
    assert (await ask("SELECT cost FROM order_items", supplier_ctx)).rows == [{"cost": 77.0}]
    for side in (store_ctx, supplier_ctx):
        order = (await ask("SELECT * FROM orders", side)).rows[0]
        assert not {name for name in order if "idempotency" in name or "deleted" in name}
