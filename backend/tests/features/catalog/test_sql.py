"""The restricted catalogue SQL: grammar and account isolation (G1.6)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.importer import PriceListImporter
from gorbusha.features.catalog.application.sql_query import (
    SqlRefusalError,
    SqlRunner,
    parse,
)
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


def test_the_parser_accepts_the_documented_grammar() -> None:
    query = parse(
        "SELECT name, sale_price FROM products "
        "WHERE category = 'phones' ORDER BY sale_price DESC LIMIT 5"
    )

    assert query.columns == ("name", "sale_price")
    assert query.order == "sale_price"
    assert query.descending
    assert query.limit == 5


def test_the_parser_refuses_everything_outside_the_grammar() -> None:
    for sql in (
        "SELECT password FROM products",
        "SELECT name FROM users",
        "SELECT name FROM products; DROP TABLE products",
        "SELECT name FROM products LIMIT 5000",
        "SELECT count(*) FROM products",
        "SELECT name FROM products WHERE category = phones",
    ):
        assert _refuses(sql)


def _refuses(sql: str) -> bool:
    try:
        parse(sql)
    except SqlRefusalError:
        return True
    return False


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

    assert mine.error is None
    assert mine.rows == [["iPhone 15", Decimal("1000"), 5]]
    assert theirs.error is None
    assert [item[0] for item in theirs.rows] == ["AirPods Pro", "iPhone 15"]


async def test_a_bad_statement_is_a_readable_refusal(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(homes)
    answer = await SqlRunner(homes.transactions).run(Home.RU, org, "SELECT password FROM products")

    assert (answer.columns, answer.rows, answer.error) == ([], [], "column_unknown")


async def test_star_returns_the_allowed_columns(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    org = await seed(homes)
    answer = await SqlRunner(homes.transactions).run(Home.RU, org, "SELECT * FROM products LIMIT 1")

    assert answer.error is None
    assert "sale_price" in answer.columns
    assert "purchase_price" not in answer.columns
    assert len(answer.rows[0]) == len(answer.columns)
