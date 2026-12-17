"""The catalogue SQL console: tables, isolation and refusals (G1.6)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.importer import PriceListImporter
from gorbusha.features.catalog.application.sql_query import SqlRunner, StoreSqlRunner
from gorbusha.features.catalog.contracts.events import PriceChanged, PriceListUpdated
from gorbusha.features.catalog.domain.imports import ParsedRow, ParseResult
from gorbusha.features.catalog.infrastructure.records import PriceList, PriceListImport, Vendor
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.features.catalog.intake_bench import code_reader
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot
from tests.support.unused_objects import UNUSED_OBJECTS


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


async def seed(db: DatabaseAccess) -> uuid.UUID:
    org, user, vendor, price_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    async with db.transactions.begin(TenancyScope(user, org)) as session:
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
        db.transactions,
        UNUSED_OBJECTS,
        EventOutbox(EventTypes([PriceListUpdated, PriceChanged])),
        code_reader(),
    )._write(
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


async def test_a_query_reads_only_the_account(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    org = await seed(db)
    other = await seed(db)
    runner = SqlRunner(db.transactions)

    mine = await runner.run(
        org,
        "SELECT name, sale_price, stock FROM products "
        "WHERE category = 'phones' ORDER BY sale_price DESC LIMIT 1",
    )
    theirs = await runner.run(other, "SELECT name FROM products ORDER BY name")
    mine_offers = await runner.run(org, "SELECT count(*) FROM product_offers")
    theirs_offers = await runner.run(other, "SELECT count(*) FROM product_offers")

    assert mine.error is None
    assert mine.rows == [["iPhone 15", 1000.0, 5]]
    assert theirs.error is None
    assert [item[0] for item in theirs.rows] == ["AirPods Pro", "iPhone 15"]
    assert mine_offers.rows == [[2]]
    assert theirs_offers.rows == [[2]]


async def test_every_catalogue_table_is_queryable(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    org = await seed(db)
    runner = SqlRunner(db.transactions)

    offers = await runner.run(
        org,
        "SELECT v.name, count(*) AS offers FROM vendors v "
        "JOIN product_offers o ON o.vendor_id = v.id GROUP BY v.name",
    )
    lists = await runner.run(org, "SELECT count(*) FROM price_lists")
    aliases = await runner.run(org, "SELECT count(*) FROM catalog_product_aliases")
    views = await runner.run(org, "SELECT count(*) FROM catalog_views")
    exports = await runner.run(org, "SELECT count(*) FROM catalog_exports")
    runs = await runner.run(org, "SELECT count(*) FROM catalog_runs")

    assert offers.error is None
    assert offers.rows == [["Vendor", 2]]
    assert lists.rows == [[1]]
    assert aliases.rows == [[2]]
    assert views.error is None
    assert exports.error is None
    assert runs.error is None


async def test_a_cte_and_duplicate_labels_stay_readable(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(db)

    answer = await SqlRunner(db.transactions).run(
        org,
        "WITH cheap AS (SELECT * FROM product_offers WHERE price < 500) "
        "SELECT 'same' AS label, 'same' AS label, count(*) FROM cheap",
    )

    assert answer.error is None
    assert answer.columns == ["label", "label_2", "count"]
    assert answer.rows == [["same", "same", 1]]


async def test_only_catalogue_tables_pass_the_plan(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    org = await seed(db)

    answer = await SqlRunner(db.transactions).run(org, "SELECT count(*) FROM memberships")

    assert answer.error == "table_not_allowed"


async def test_writes_are_allowed_but_schema_changes_are_refused(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(db)
    runner = SqlRunner(db.transactions)
    vendor = uuid.uuid4()

    inserted = await runner.run(
        org,
        f"INSERT INTO vendors (id, org_id, name, normalized_name) "  # noqa: S608  # nosec B608
        f"VALUES ('{vendor}', '{org}', 'Writable', 'writable')",
    )
    updated = await runner.run(
        org,
        f"UPDATE vendors SET name = 'Writable 2', normalized_name = 'writable 2' "  # noqa: S608  # nosec B608
        f"WHERE id = '{vendor}'",
    )
    deleted = await runner.run(
        org,
        f"DELETE FROM vendors WHERE id = '{vendor}'",  # noqa: S608  # nosec B608 — the fixture's own UUID
    )
    forbidden = await runner.run(org, "DELETE FROM memberships")
    split = await runner.run(org, "SELECT 1; DROP TABLE vendors")
    scope = await runner.run(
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
        answer = await runner.run(org, ddl)
        assert answer.error is not None


async def test_truncate_clears_only_the_account_rows(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    org = await seed(db)
    other = await seed(db)
    runner = SqlRunner(db.transactions)

    truncated = await runner.run(org, "TRUNCATE TABLE catalog_product_aliases")
    mine = await runner.run(org, "SELECT count(*) FROM catalog_product_aliases")
    theirs = await runner.run(other, "SELECT count(*) FROM catalog_product_aliases")

    assert truncated.error is None
    assert truncated.columns == ["affected"]
    assert truncated.rows == [[2]]
    assert mine.rows == [[0]]
    assert theirs.rows == [[2]]


async def test_star_returns_the_view_columns(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    org = await seed(db)
    answer = await SqlRunner(db.transactions).run(org, "SELECT * FROM products LIMIT 1")

    assert answer.error is None
    assert "sale_price" in answer.columns
    assert "purchase_price" not in answer.columns
    assert len(answer.rows[0]) == len(answer.columns)


async def test_the_store_runner_reads_the_market_and_refuses_writes(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(db)
    runner = StoreSqlRunner(db.transactions)

    market = await runner.run(org, "SELECT count(*) FROM market_catalog")
    write = await runner.run(org, "DELETE FROM market_listings")
    internal = await runner.run(org, "SELECT count(*) FROM memberships")

    assert market.error is None
    assert market.rows == [[2]]
    assert write.error is not None
    assert internal.error == "table_not_allowed"


async def test_a_data_modifying_cte_is_refused_for_read_only_callers(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(db)
    store = StoreSqlRunner(db.transactions)
    leo = SqlRunner(db.transactions, writes=False)
    store_write = await store.run(
        org,
        f"WITH x AS (UPDATE organizations SET name = 'hacked' WHERE id = '{org}' RETURNING id) "  # noqa: S608  # nosec B608
        "SELECT * FROM x",
    )
    leo_write = await leo.run(
        org,
        "WITH x AS (UPDATE catalog_products SET name = 'hacked' RETURNING id) SELECT * FROM x",
    )
    function = await store.run(
        org,
        f"SELECT * FROM workspaces_public_owners(ARRAY['{org}']::uuid[])",  # noqa: S608  # nosec B608
    )
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        name = await session.scalar(select(Organization.name).where(Organization.id == org))
    assert store_write.error == "statement_not_allowed"
    assert leo_write.error == "statement_not_allowed"
    assert function.error == "function_not_allowed"
    assert name == "Supplier"
