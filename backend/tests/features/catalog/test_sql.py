"""The catalogue SQL console: tables, isolation and refusals (G1.6)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.importer import PriceListImporter
from gorbusha.features.catalog.application.sql_query import SqlRunner, StoreSqlRunner
from gorbusha.features.catalog.contracts.events import PriceChanged, PriceListUpdated
from gorbusha.features.catalog.domain.imports import ParsedRow, ParseResult
from gorbusha.features.catalog.infrastructure.records import (
    PriceList,
    PriceListImport,
    Vendor,
)
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


def row(name: str, brand: str, price: str, sku: str, stock: int) -> ParsedRow:
    return ParsedRow(
        row=2,
        name=name,
        brand=brand,
        sku=sku,
        price=Decimal(price),
        stock=stock,
        currency="RUB",
        storage=None,
        place=None,
    )


async def seed(homes: DatabaseAccess) -> uuid.UUID:
    org, user, vendor, price_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, user, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"supplier-{org.hex[:8]}",
                name="Supplier",
                kind="supplier",
                created_by=user,
            )
        )
        await session.flush()
        session.add(
            Membership(
                id=uuid.uuid4(),
                org_id=org,
                user_id=user,
                role="owner",
                job_title="head",
            )
        )
        session.add(Vendor(id=vendor, org_id=org, name="Vendor", normalized_name="vendor"))
        await session.flush()
        session.add(
            PriceList(
                id=price_id,
                org_id=org,
                vendor_id=vendor,
                kind="price",
                file_name="price.csv",
                file_key=str(price_id),
                file_size=10,
                status="processing",
                uploaded_at=datetime.now(UTC),
            )
        )
        session.add(
            PriceListImport(
                id=uuid.uuid4(), org_id=org, price_list_id=price_id, status="processing"
            )
        )
    await PriceListImporter(
        homes.transactions, {}, EventOutbox(EventTypes([PriceListUpdated, PriceChanged]))
    )._write(
        Home.RU,
        org,
        price_id,
        ParseResult(
            (
                row("iPhone 15", "Apple", "1000", "IPHONE", 5),
                row("AirPods Pro", "Apple", "200", "AIRPODS", 10),
            ),
            (),
        ),
    )
    return org


async def test_a_query_reads_only_the_account(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    org = await seed(homes)
    other = await seed(homes)
    runner = SqlRunner(homes.transactions)

    mine = await runner.run(
        Home.RU,
        org,
        "SELECT name, sale_price, stock FROM products "
        "WHERE category = 'phones' ORDER BY sale_price DESC LIMIT 1",
    )
    theirs = await runner.run(Home.RU, other, "SELECT name FROM products ORDER BY name")
    mine_offers = await runner.run(Home.RU, org, "SELECT count(*) FROM product_offers")
    theirs_offers = await runner.run(Home.RU, other, "SELECT count(*) FROM product_offers")

    assert mine.error is None
    assert mine.rows == [["iPhone 15", 1000.0, 5]]
    assert theirs.error is None
    assert [item[0] for item in theirs.rows] == ["AirPods Pro", "iPhone 15"]
    assert mine_offers.rows == [[2]]
    assert theirs_offers.rows == [[2]]


async def test_every_catalogue_table_is_queryable(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    org = await seed(homes)
    runner = SqlRunner(homes.transactions)

    offers = await runner.run(
        Home.RU,
        org,
        "SELECT v.name, count(*) AS offers FROM vendors v "
        "JOIN product_offers o ON o.vendor_id = v.id GROUP BY v.name",
    )
    lists = await runner.run(Home.RU, org, "SELECT count(*) FROM price_lists")
    aliases = await runner.run(Home.RU, org, "SELECT count(*) FROM catalog_product_aliases")
    views = await runner.run(Home.RU, org, "SELECT count(*) FROM catalog_views")
    exports = await runner.run(Home.RU, org, "SELECT count(*) FROM catalog_exports")
    runs = await runner.run(Home.RU, org, "SELECT count(*) FROM catalog_runs")

    assert offers.error is None
    assert offers.rows == [["Vendor", 2]]
    assert lists.rows == [[1]]
    assert aliases.rows == [[2]]
    assert views.error is None
    assert exports.error is None
    assert runs.error is None


async def test_a_cte_and_duplicate_labels_stay_readable(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(homes)

    answer = await SqlRunner(homes.transactions).run(
        Home.RU,
        org,
        "WITH cheap AS (SELECT * FROM product_offers WHERE price < 500) "
        "SELECT 'same' AS label, 'same' AS label, count(*) FROM cheap",
    )

    assert answer.error is None
    assert answer.columns == ["label", "label_2", "count"]
    assert answer.rows == [["same", "same", 1]]


async def test_only_catalogue_tables_pass_the_plan(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(homes)

    answer = await SqlRunner(homes.transactions).run(
        Home.RU, org, "SELECT count(*) FROM memberships"
    )

    assert answer.error == "table_not_allowed"


async def test_writes_are_allowed_but_schema_changes_are_refused(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(homes)
    runner = SqlRunner(homes.transactions)
    vendor = uuid.uuid4()

    inserted = await runner.run(
        Home.RU,
        org,
        f"INSERT INTO vendors (id, org_id, name, normalized_name) "  # noqa: S608  # nosec B608
        f"VALUES ('{vendor}', '{org}', 'Writable', 'writable')",
    )
    updated = await runner.run(
        Home.RU,
        org,
        f"UPDATE vendors SET name = 'Writable 2', normalized_name = 'writable 2' "  # noqa: S608  # nosec B608
        f"WHERE id = '{vendor}'",
    )
    deleted = await runner.run(
        Home.RU,
        org,
        f"DELETE FROM vendors WHERE id = '{vendor}'",  # noqa: S608  # nosec B608 — the fixture's own UUID
    )
    forbidden = await runner.run(Home.RU, org, "DELETE FROM memberships")
    split = await runner.run(Home.RU, org, "SELECT 1; DROP TABLE vendors")
    scope = await runner.run(
        Home.RU,
        org,
        "SELECT set_config('app.org_id', '00000000-0000-0000-0000-000000000000', true)",
    )

    assert inserted.error is None
    assert inserted.columns == ["affected"]
    assert inserted.rows == [[1]]
    assert updated.error is None
    assert updated.rows == [[1]]
    assert deleted.error is None
    assert deleted.rows == [[1]]
    assert forbidden.error in {"table_not_allowed", "query_failed"}
    assert split.error == "multiple_statements"
    assert scope.error == "function_not_allowed"
    for ddl in (
        "CREATE TABLE intruders (id integer)",
        "ALTER TABLE vendors ADD COLUMN note text",
        "ALTER TABLE vendors RENAME TO shops",
        "DROP TABLE vendors",
    ):
        answer = await runner.run(Home.RU, org, ddl)
        assert answer.error is not None


async def test_truncate_clears_only_the_account_rows(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(homes)
    other = await seed(homes)
    runner = SqlRunner(homes.transactions)

    truncated = await runner.run(Home.RU, org, "TRUNCATE TABLE catalog_product_aliases")
    mine = await runner.run(Home.RU, org, "SELECT count(*) FROM catalog_product_aliases")
    theirs = await runner.run(Home.RU, other, "SELECT count(*) FROM catalog_product_aliases")

    assert truncated.error is None
    assert truncated.columns == ["affected"]
    assert truncated.rows == [[2]]
    assert mine.rows == [[0]]
    assert theirs.rows == [[2]]


async def test_star_returns_the_view_columns(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    org = await seed(homes)
    answer = await SqlRunner(homes.transactions).run(Home.RU, org, "SELECT * FROM products LIMIT 1")

    assert answer.error is None
    assert "sale_price" in answer.columns
    assert "purchase_price" not in answer.columns
    assert len(answer.rows[0]) == len(answer.columns)


async def test_the_store_runner_reads_the_market_and_refuses_writes(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(homes)
    runner = StoreSqlRunner(homes.transactions)

    market = await runner.run(Home.RU, org, "SELECT count(*) FROM market_catalog")
    write = await runner.run(Home.RU, org, "DELETE FROM market_listings")
    internal = await runner.run(Home.RU, org, "SELECT count(*) FROM memberships")

    assert market.error is None
    assert market.rows == [[2]]
    assert write.error is not None
    assert internal.error == "table_not_allowed"
