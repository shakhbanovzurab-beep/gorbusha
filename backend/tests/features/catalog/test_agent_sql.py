"""Leo's SQL reads of the catalogue: by the account's side, and never a write (ADR 0098 LO-D4).

A supplier reads its own catalogue tables, a store its market's views; a run of the page's
editor comes back with its rows, not only on the screen; and any statement that would change a
row is refused here — Leo changes rows only through `catalog.change_rows` and its card.
"""

import uuid
from datetime import UTC, datetime, timedelta

import sqlalchemy as sa

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.channels.agent_sql import sql_tools
from gorbusha.features.catalog.channels.agent_sql_models import (
    QueryProducts,
    SchemaArgs,
    SqlInput,
)
from gorbusha.features.catalog.infrastructure.records import CatalogProduct
from tests.features.catalog.catalog_seats import PRODUCTS, account, account_ports
from tests.harness.database_access import DatabaseAccess


def tool(db: DatabaseAccess, name: str) -> ReadTool:  # type: ignore[type-arg]
    found = next(
        item for item in sql_tools(db.transactions, account_ports()) if item.spec.name == name
    )
    assert isinstance(found, ReadTool)
    return found


def context(user: uuid.UUID, org: uuid.UUID) -> ToolContext:
    return ToolContext(
        TenancyScope(user, org), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=10)
    )


async def test_a_supplier_s_editor_run_returns_its_rows_and_formatted_statement(
    db: DatabaseAccess,
) -> None:
    org, user = await account(db, "supplier")
    run = SqlInput(action="run", sql="select name from catalog_products order by name limit 5")

    result = await tool(db, "catalog.sql").run(run, context(user, org))

    assert result.error is None
    assert result.output is not None
    assert result.output.error is None
    assert result.output.rows == [{"name": name} for name in PRODUCTS]
    assert result.output.sql.startswith("SELECT name\nFROM catalog_products")


async def test_leo_s_query_never_changes_a_row(db: DatabaseAccess) -> None:
    org, user = await account(db, "supplier")
    query = tool(db, "catalog.query")
    statements = (
        "UPDATE catalog_products SET name = 'Gone'",
        "DELETE FROM catalog_products",
        "TRUNCATE catalog_products",
    )

    answers = [await query.run(QueryProducts(sql=sql), context(user, org)) for sql in statements]
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        names = sorted(await session.scalars(sa.select(CatalogProduct.name)))

    assert [answer.output.error for answer in answers if answer.output] == [
        "statement_not_allowed", "statement_not_allowed", "statement_not_allowed",
    ]  # fmt: skip
    assert names == list(PRODUCTS)


async def test_a_store_reads_its_market_and_no_supplier_s_tables(db: DatabaseAccess) -> None:
    org, user = await account(db, "store")
    query, schema = tool(db, "catalog.query"), tool(db, "catalog.schema")

    market = await query.run(
        QueryProducts(sql="SELECT count(*) FROM market_catalog"), context(user, org)
    )
    foreign = await query.run(QueryProducts(sql="SELECT name FROM vendors"), context(user, org))
    tables = await schema.run(SchemaArgs(), context(user, org))

    assert market.output is not None
    assert market.output.error is None
    assert foreign.output is not None
    assert foreign.output.error == "table_not_allowed"
    assert tables.output is not None
    names = {table.name for table in tables.output.tables}
    assert "market_catalog" in names
    assert "vendors" not in names
    assert "markup_rules" not in names
