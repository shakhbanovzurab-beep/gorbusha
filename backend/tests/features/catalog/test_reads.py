"""Reading the supplier catalogue: filters, order, totals and one product (G1.3)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.pagination.page import PageRequest
from gorbusha.features.catalog.application.catalog_query import (
    CatalogFilters,
    CatalogSort,
    StockFilter,
)
from gorbusha.features.catalog.application.catalog_reads import CatalogReads
from gorbusha.features.catalog.application.importer import PriceListImporter
from gorbusha.features.catalog.contracts.events import PriceChanged, PriceListUpdated
from gorbusha.features.catalog.domain.imports import ParsedRow, ParseResult
from gorbusha.features.catalog.domain.places import OfferPlace, PlaceKind
from gorbusha.features.catalog.infrastructure.market_records import MarkupRule
from gorbusha.features.catalog.infrastructure.records import PriceList, PriceListImport, Vendor
from tests.features.catalog.intake_bench import code_reader
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot
from tests.support.unused_objects import UNUSED_OBJECTS


def row(  # noqa: PLR0913, PLR0917 — one argument per column of the fixture
    name: str,
    brand: str,
    price: str,
    stock: int,
    sku: str,
    country: str | None = None,
) -> ParsedRow:
    return ParsedRow(
        row=2,
        name=name,
        brand=brand,
        sku=sku,
        price=Decimal(price),
        stock=stock,
        currency="RUB",
        storage=None,
        place=None if country is None else OfferPlace(PlaceKind.COUNTRY, code=country),
    )


async def seed(db: DatabaseAccess) -> uuid.UUID:
    org, user = uuid.uuid4(), uuid.uuid4()
    vendors = (uuid.uuid4(), uuid.uuid4())
    lists = (uuid.uuid4(), uuid.uuid4())
    async with db.transactions.begin(TenancyScope(user, org)) as session:
        session.add(
            MarkupRule(
                id=uuid.uuid4(),
                org_id=org,
                scope="category",
                target="phones",
                kind="percent",
                value=Decimal("10"),
                active=True,
                priority=0,
            )
        )
        for index, vendor in enumerate(vendors):
            session.add(
                Vendor(
                    id=vendor,
                    org_id=org,
                    name=f"Vendor {index}",
                    normalized_name=f"vendor {index}",
                )
            )
        await session.flush()
        for index, price_id in enumerate(lists):
            session.add(
                PriceList(
                    id=price_id,
                    org_id=org,
                    vendor_id=vendors[index],
                    kind="price",
                    file_name="price.csv",
                    file_key=f"k{index}",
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
    importer = PriceListImporter(
        db.transactions,
        UNUSED_OBJECTS,
        EventOutbox(EventTypes([PriceListUpdated, PriceChanged])),
        code_reader(),
    )
    await importer._write(
        org,
        lists[0],
        ParseResult(
            (
                row("iPhone 15", "Apple", "1000", 5, "A-IPHONE", "IN"),
                row("Galaxy S24", "Samsung", "800", 0, "A-GALAXY", "US"),
                row("AirPods Pro", "Apple", "200", 10, "A-AIRPODS"),
            ),
            (),
        ),
    )
    await importer._write(
        org,
        lists[1],
        ParseResult((row("iPhone 15", "Apple", "950", 2, "B-IPHONE", "IN"),), ()),
    )
    return org


async def test_the_page_filters_sorts_and_counts(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    org = await seed(db)
    reads = CatalogReads(db.transactions)

    page = await reads.products(org, CatalogFilters(), PageRequest(10))

    assert [item.name for item in page.items] == ["AirPods Pro", "Galaxy S24", "iPhone 15"]
    assert page.totals.products == 3
    assert page.totals.offers == 4
    assert (page.totals.in_stock, page.totals.out_of_stock) == (2, 1)
    assert {facet.value: facet.count for facet in page.facets.categories} == {
        "phones": 2,
        "audio": 1,
    }
    assert {facet.label for facet in page.facets.vendors} == {"Vendor 0", "Vendor 1"}
    iphone = next(item for item in page.items if item.key == "Apple|iphone 15")
    assert (iphone.offers_count, iphone.purchase, iphone.sale) == (
        2,
        Decimal("950"),
        Decimal("1050"),
    )
    assert (iphone.markup_kind, iphone.markup_value) == ("percent", Decimal("10"))


async def test_the_toolbar_narrows_the_rows(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    org = await seed(db)
    reads = CatalogReads(db.transactions)

    async def names(filters: CatalogFilters) -> list[str]:
        page = await reads.products(org, filters, PageRequest(10))
        return [item.name for item in page.items]

    assert await names(CatalogFilters(query="iphone")) == ["iPhone 15"]
    assert await names(CatalogFilters(categories=("audio",))) == ["AirPods Pro"]
    assert await names(CatalogFilters(stock=StockFilter.OUT)) == ["Galaxy S24"]
    assert await names(CatalogFilters(min_price=Decimal("900"))) == ["iPhone 15"]
    assert await names(CatalogFilters(min_offers=2)) == ["iPhone 15"]
    assert await names(CatalogFilters(min_price=Decimal("100"), max_price=Decimal("850"))) == [
        "AirPods Pro",
        "Galaxy S24",
    ]


async def test_the_sort_and_cursor_walk_the_catalogue(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(db)
    reads = CatalogReads(db.transactions)

    price = await reads.products(org, CatalogFilters(sort=CatalogSort.PRICE_ASC), PageRequest(2))
    assert [item.purchase for item in price.items] == [Decimal("200"), Decimal("800")]
    assert price.next_cursor is not None
    second = await reads.products(
        org,
        CatalogFilters(sort=CatalogSort.PRICE_ASC),
        PageRequest(2, price.next_cursor),
    )
    assert [item.purchase for item in second.items] == [Decimal("950")]
    assert second.next_cursor is None

    offers = await reads.products(
        org, CatalogFilters(sort=CatalogSort.OFFERS_DESC), PageRequest(10)
    )
    assert offers.items[0].name == "iPhone 15"


async def test_the_card_shows_every_offer_and_the_best_one(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(db)
    detail = await CatalogReads(db.transactions).product(org, "Apple|iphone 15")

    assert [offer.price for offer in detail.offers] == [Decimal("950"), Decimal("1000")]
    assert (detail.purchase, detail.sale, detail.margin) == (
        Decimal("950"),
        Decimal("1050"),
        Decimal("100"),
    )
    assert (detail.markup_kind, detail.markup_value) == ("percent", Decimal("10"))
    assert {offer.price for offer in detail.history} == {Decimal("1000"), Decimal("950")}


async def test_a_missing_product_is_not_found(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    org = await seed(db)

    with pytest.raises(AppError) as raised:
        await CatalogReads(db.transactions).product(org, "nobody|nothing")

    assert raised.value.code == "product_not_found"


async def test_analytics_counts_offers_suppliers_and_the_price_spread(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = await seed(db)
    facts = await CatalogReads(db.transactions).analytics(org)

    assert (facts.products, facts.offers, facts.suppliers) == (3, 4, 2)
    assert facts.in_stock == 2
    assert facts.average_margin_percent == Decimal("7.68")
    assert facts.savings == Decimal("50")
    assert [(item.name, item.best, item.highest, item.spread) for item in facts.opportunities] == [
        ("iPhone 15", Decimal("950"), Decimal("1000"), Decimal("50"))
    ]
    assert {item.name: (item.wins, item.offers) for item in facts.suppliers_top} == {
        "Vendor 0": (2, 3),
        "Vendor 1": (1, 1),
    }
    assert {item.code: (item.wins, item.offers) for item in facts.countries_top} == {
        "IN": (1, 2),
        "US": (1, 1),
    }
