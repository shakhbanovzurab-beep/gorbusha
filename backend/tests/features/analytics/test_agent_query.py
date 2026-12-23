"""Leo's analytics SQL and handbook match the account's side of the market."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.agent.domain.budgets import estimate_tokens
from gorbusha.features.analytics.channels.agent_charts import ChartArgs
from gorbusha.features.analytics.channels.agent_query import (
    GUIDE_BUDGET,
    GuideArgs,
    QueryArgs,
    QueryOut,
    guide_tool,
    query_tool,
)
from gorbusha.features.analytics.channels.agent_query_tables import handbook, side_header
from gorbusha.features.inventory.infrastructure.records import StoreMarkup, StoreProduct
from gorbusha.features.orders.infrastructure.records import Order, OrderItem
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from tests.features.orders.test_send import seed
from tests.harness.database_access import DatabaseAccess

MOSCOW = BusinessCalendar.named("Europe/Moscow")


def ports() -> PortDirectory:
    directory = PortDirectory()
    directory.install([ACCOUNT_READER.bind(AccountDirectory())])
    return directory


def context(org: uuid.UUID, user: uuid.UUID) -> ToolContext:
    return ToolContext(
        TenancyScope(user, org), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=30)
    )


async def seed_store(
    db: DatabaseAccess,
) -> tuple[uuid.UUID, uuid.UUID, list[tuple[uuid.UUID, uuid.UUID]]]:
    store, user, offers = await seed(db)
    async with db.transactions.begin(TenancyScope(user, store)) as session:
        session.add(
            StoreProduct(
                id=uuid.uuid4(),
                org_id=store,
                product_id=None,
                sku="M-1",
                name="Manual Phone",
                category="phones",
                manual=True,
                purchase_price=Decimal("1000"),
                stock_adjustment=3,
            )
        )
        session.add(StoreMarkup(org_id=store, kind="percent", value=Decimal("5")))
    return store, user, offers


async def test_a_store_queries_its_assortment_and_market_views_only(
    db: DatabaseAccess,
) -> None:
    store, user, offers = await seed_store(db)
    tool = query_tool(db.transactions, ports(), MOSCOW)
    store_ctx = context(store, user)
    supplier, _product = offers[0]
    supplier_ctx = context(supplier, uuid.uuid4())

    market = await tool.run(
        QueryArgs(sql="SELECT count(*)::int AS n FROM market_catalog"), store_ctx
    )
    own = await tool.run(QueryArgs(sql="SELECT count(*)::int AS n FROM store_products"), store_ctx)
    markup = await tool.run(
        QueryArgs(sql="SELECT count(*)::int AS n FROM store_markups"), store_ctx
    )
    denied = await tool.run(
        QueryArgs(sql="SELECT count(*)::int AS n FROM market_listings"), store_ctx
    )
    supplier_catalogue = await tool.run(
        QueryArgs(sql="SELECT count(*)::int AS n FROM catalog_products"), store_ctx
    )

    assert market.output is not None
    assert market.output.error is None
    assert market.output.rows == [{"n": 2}]
    assert own.output is not None
    assert own.output.error is None
    assert own.output.rows == [{"n": 1}]
    assert markup.output is not None
    assert markup.output.error is None
    assert markup.output.rows == [{"n": 1}]
    assert denied.output is not None
    assert denied.output.error is None
    assert denied.output.rows == [{"n": 0}]
    assert supplier_catalogue.output is not None
    assert supplier_catalogue.output.error is None
    assert supplier_catalogue.output.rows == [{"n": 0}]

    listing = await tool.run(
        QueryArgs(sql="SELECT count(*)::int AS n FROM market_listings"), supplier_ctx
    )
    store_market = await tool.run(
        QueryArgs(sql="SELECT count(*)::int AS n FROM market_catalog"), supplier_ctx
    )
    store_goods = await tool.run(
        QueryArgs(sql="SELECT count(*)::int AS n FROM store_products"), supplier_ctx
    )

    assert listing.output is not None
    assert listing.output.error is None
    assert listing.output.rows == [{"n": 1}]
    assert store_market.output is not None
    assert store_market.output.error == "table_not_allowed"
    assert store_goods.output is not None
    assert store_goods.output.error == "table_not_allowed"

    # SQL, спрятанный в тексте для функции, читал бы любые таблицы мимо списка (ADR 0116).
    hidden = await tool.run(
        QueryArgs(sql="SELECT query_to_xml_and_xmlschema('TABLE users', true, false, '')"),
        supplier_ctx,
    )
    assert hidden.output is not None
    assert hidden.output.error == "function_not_allowed"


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


async def test_the_handbook_is_tailored_to_the_account_side(db: DatabaseAccess) -> None:
    store, user, offers = await seed_store(db)
    supplier, _product = offers[0]
    directory = ports()
    guide = guide_tool(db.transactions, directory)

    store_schema = await guide.run(GuideArgs(topic="schema"), context(store, user))
    supplier_schema = await guide.run(GuideArgs(topic="schema"), context(supplier, uuid.uuid4()))

    assert store_schema.output is not None
    assert "Account side: STORE." in store_schema.output.text
    assert "### `store_products`" in store_schema.output.text
    assert "### `market_catalog`" in store_schema.output.text
    assert "market_listings.sale_price" not in store_schema.output.text
    assert "The store's current market row" not in store_schema.output.text
    assert supplier_schema.output is not None
    assert "Account side: SUPPLIER." in supplier_schema.output.text
    assert "### `market_listings`" in supplier_schema.output.text
    assert "### `store_products`" not in supplier_schema.output.text
    assert estimate_tokens(store_schema.output.text) <= GUIDE_BUDGET
    assert estimate_tokens(supplier_schema.output.text) <= GUIDE_BUDGET


async def test_every_handbook_example_runs_on_its_side(db: DatabaseAccess) -> None:
    store, user, offers = await seed_store(db)
    supplier, _product = offers[0]
    directory = ports()
    tool = query_tool(db.transactions, directory, MOSCOW)

    for kind, tool_ctx in (
        (AccountKind.STORE, context(store, user)),
        (AccountKind.SUPPLIER, context(supplier, uuid.uuid4())),
    ):
        examples = handbook("examples", kind).removeprefix(side_header(kind)).strip()
        blocks = [block.strip() for block in examples.split(";") if block.strip()]
        assert blocks
        for index, block in enumerate(blocks):
            answer = await tool.run(QueryArgs(sql=block), tool_ctx)
            assert answer.output is not None
            assert answer.output.error is None, (
                f"{kind.value} example {index + 1} failed with {answer.output.error}"
            )


async def test_a_store_price_query_draws_its_chart_over_its_own_goods(
    db: DatabaseAccess,
) -> None:
    store, user, _offers = await seed_store(db)
    async with db.transactions.begin(TenancyScope(user, store)) as session:
        session.add(
            StoreProduct(
                id=uuid.uuid4(),
                org_id=store,
                product_id=None,
                sku="M-2",
                name="Manual Laptop",
                category="laptops",
                manual=True,
                purchase_price=Decimal("50000"),
                stock_adjustment=1,
            )
        )
    tool = query_tool(db.transactions, ports(), MOSCOW)
    answer = await tool.run(
        QueryArgs(
            sql=(
                "SELECT category, count(*)::int AS products, "
                "ROUND(AVG(purchase_price), 2) AS average_purchase "
                "FROM store_products WHERE manual AND hidden_at IS NULL "
                "GROUP BY category ORDER BY products DESC LIMIT 20"
            ),
            chart=ChartArgs(shape="bar", title="Average purchase price by category"),
        ),
        context(store, user),
    )

    assert answer.output is not None
    assert answer.output.error is None
    assert answer.output.chart_drawn is True
    assert answer.output.chart_error is None
    assert len(answer.output.rows) == 2
    assert len(answer.artifacts) == 1


async def test_progress_identity_follows_result_data_and_sql_errors_are_safe(
    db: DatabaseAccess,
) -> None:
    store, user, _offers = await seed_store(db)
    tool = query_tool(db.transactions, ports(), MOSCOW)
    tool_ctx = context(store, user)

    first = await tool.run(
        QueryArgs(sql="SELECT count(*)::int AS a FROM store_products WHERE sku = 'missing'"),
        tool_ctx,
    )
    second = await tool.run(
        QueryArgs(sql="SELECT count(*)::int AS b FROM store_products WHERE sku = 'missing'"),
        tool_ctx,
    )
    broken = await tool.run(
        QueryArgs(sql="SELECT s.no_such_column FROM store_products s"), tool_ctx
    )

    assert first.output is not None
    assert first.output.error is None
    assert first.output.chart_drawn is False
    assert second.output is not None
    assert second.output.error is None
    assert first.progress_key is not None
    assert first.progress_key == second.progress_key
    assert broken.output is not None
    assert broken.output.error == "unknown_column"
    assert broken.output.error_detail == "s.no_such_column"
    assert broken.output.chart_drawn is False
    assert broken.progress_key is None
