"""The store market: safe rows, filters, detail and the store gate (G1.5)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
import sqlalchemy as sa

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.pagination.page import PageRequest
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.catalog_query import StockFilter
from gorbusha.features.catalog.application.importer import (
    PriceListImporter,
    recompute_listings,
)
from gorbusha.features.catalog.application.market_query import MarketFilters, MarketSort
from gorbusha.features.catalog.application.market_reads import MarketReads
from gorbusha.features.catalog.channels.http.access import require_store
from gorbusha.features.catalog.contracts.events import PriceChanged, PriceListUpdated
from gorbusha.features.catalog.domain.imports import ParsedRow, ParseResult
from gorbusha.features.catalog.infrastructure.records import (
    MarketListing,
    MarkupRule,
    PriceList,
    PriceListImport,
    Vendor,
)
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.domain.accounts import AccountKind, JobTitle
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.harness.connections import fetch_rows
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


async def seed_supplier(homes: DatabaseAccess, rows: tuple[ParsedRow, ...]) -> uuid.UUID:
    org, user, vendor, price_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, user, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"supplier-{org.hex[:8]}",
                name="Supplier",
                kind=AccountKind.SUPPLIER.value,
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
                job_title=JobTitle.HEAD.value,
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
    )._write(Home.RU, org, price_id, ParseResult(rows, ()))
    return org


async def seed_store(homes: DatabaseAccess) -> tuple[uuid.UUID, uuid.UUID]:
    user, org = uuid.uuid4(), uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, user, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"store-{org.hex[:8]}",
                name="Store",
                kind=AccountKind.STORE.value,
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
                job_title=JobTitle.HEAD.value,
            )
        )
    return user, org


async def test_the_market_shows_both_suppliers_and_only_sale_prices(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    first = await seed_supplier(
        homes,
        (
            row("iPhone 15", "Apple", "1000", "A-IPHONE", 5),
            row("AirPods Pro", "Apple", "200", "A-AIRPODS", 10),
        ),
    )
    second = await seed_supplier(
        homes,
        (
            row("iPhone 15", "Apple", "900", "B-IPHONE", 0),
            row("Galaxy S24", "Samsung", "700", "B-GALAXY", 3),
        ),
    )

    page = await MarketReads(homes.transactions).rows(Home.RU, MarketFilters(), PageRequest(10))

    assert len(page.items) == 4
    assert {item.supplier.id for item in page.items} == {first, second}
    assert {item.price for item in page.items} == {
        Decimal("1000"),
        Decimal("900"),
        Decimal("200"),
        Decimal("700"),
    }
    assert page.totals.products == 4
    assert page.totals.suppliers == 2
    assert (page.totals.min_price, page.totals.max_price) == (Decimal("200"), Decimal("1000"))
    assert {facet.value for facet in page.facets.categories} == {"phones", "audio"}
    for item in page.items:
        assert [offer.price for offer in item.offers] == [item.price]


async def test_every_offer_shows_its_sale_price_with_markup(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed_supplier(homes, (row("iPhone 15", "Apple", "1000", "A-IPHONE", 5),))
    async with homes.transactions.begin(TenancyScope(Home.RU, uuid.uuid4(), org)) as session:
        session.add(
            MarkupRule(
                id=uuid.uuid4(),
                org_id=org,
                scope="all",
                target="all",
                kind="percent",
                value=Decimal("20"),
                active=True,
                priority=0,
            )
        )
        product_id = await session.scalar(sa.select(MarketListing.product_id))
        assert product_id is not None
        await recompute_listings(session, org, {product_id}, datetime.now(UTC))

    page = await MarketReads(homes.transactions).rows(Home.RU, MarketFilters(), PageRequest(10))

    assert page.items[0].price == Decimal("1200")
    assert [offer.price for offer in page.items[0].offers] == [Decimal("1200")]


async def test_the_market_filters_sort_and_cursor(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    await seed_supplier(
        homes,
        (
            row("iPhone 15", "Apple", "1000", "A-IPHONE", 5),
            row("AirPods Pro", "Apple", "200", "A-AIRPODS", 10),
        ),
    )
    await seed_supplier(
        homes,
        (
            row("iPhone 15", "Apple", "900", "B-IPHONE", 0),
            row("Galaxy S24", "Samsung", "700", "B-GALAXY", 3),
        ),
    )
    reads = MarketReads(homes.transactions)

    async def names(filters: MarketFilters) -> list[str]:
        page = await reads.rows(Home.RU, filters, PageRequest(10))
        return [item.name for item in page.items]

    assert await names(MarketFilters(query="iphone")) == ["iPhone 15", "iPhone 15"]
    assert await names(MarketFilters(categories=("audio",))) == ["AirPods Pro"]
    assert await names(MarketFilters(stock=StockFilter.OUT)) == ["iPhone 15"]
    assert await names(MarketFilters(max_price=Decimal("700"))) == [
        "AirPods Pro",
        "Galaxy S24",
    ]

    first = await reads.rows(Home.RU, MarketFilters(sort=MarketSort.PRICE_ASC), PageRequest(2))
    assert [item.price for item in first.items] == [Decimal("200"), Decimal("700")]
    assert first.next_cursor is not None
    second = await reads.rows(
        Home.RU,
        MarketFilters(sort=MarketSort.PRICE_ASC),
        PageRequest(2, first.next_cursor),
    )
    assert [item.price for item in second.items] == [Decimal("900"), Decimal("1000")]


async def test_the_detail_shows_the_supplier_and_its_offers(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    await seed_supplier(homes, (row("iPhone 15", "Apple", "1000", "A-IPHONE", 5),))
    org = await seed_supplier(homes, (row("iPhone 15", "Apple", "900", "B-IPHONE", 2),))
    async with homes.transactions.begin(
        TenancyScope(Home.RU, org_id=org), read_only=True
    ) as session:
        listing_id = await session.scalar(sa.select(MarketListing.id))
    assert listing_id is not None

    detail = await MarketReads(homes.transactions).detail(Home.RU, listing_id)

    assert detail.name == "iPhone 15"
    assert detail.supplier.id == org
    assert [offer.price for offer in detail.offers] == [Decimal("900")]


async def test_the_view_never_exposes_purchase_or_markup(
    run_slot: RunSlot,
) -> None:
    columns = await fetch_columns(run_slot)
    assert "purchase_price" not in columns
    assert "markup" not in columns
    assert "sale_price" in columns


async def fetch_columns(run_slot: RunSlot) -> set[str]:
    rows = await fetch_rows(
        run_slot.claimed.connections[Home.RU],
        "SELECT column_name FROM information_schema.columns WHERE table_name = 'market_catalog'",
    )
    return {row["column_name"] for row in rows}


async def test_a_supplier_cannot_enter_the_market(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    org = await seed_supplier(homes, (row("iPhone 15", "Apple", "1000", "A-IPHONE", 5),))
    async with homes.transactions.begin(
        TenancyScope(Home.RU, org_id=org), read_only=True
    ) as session:
        user = await session.scalar(sa.select(Membership.user_id))
    assert user is not None
    ports = PortDirectory()
    ports.install([ACCOUNT_READER.bind(AccountDirectory())])
    dependency = require_store(homes.transactions, ports)

    with pytest.raises(AppError) as raised:
        await dependency(
            person=Principal(user_id=user, home=Home.RU, token_version=1), portal_role=None
        )

    assert raised.value.code == "store_only"


async def test_the_directory_lists_every_supplier_with_its_range(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    supplier = await seed_supplier(
        homes,
        (
            row("iPhone 15", "Apple", "1000", "A-1", 5),
            row("AirPods Pro", "Apple", "200", "A-2", 10),
        ),
    )
    reads = MarketReads(homes.transactions)

    found = await reads.suppliers(Home.RU)

    assert [(item.id, item.products, item.offers, item.min_price) for item in found] == [
        (supplier, 2, 2, Decimal("200"))
    ]
    assert found[0].categories == ("audio", "phones")
    assert found[0].status == "active"
