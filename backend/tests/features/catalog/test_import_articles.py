"""One name with several SKUs in one country: every article keeps its own price and stock."""

import uuid
from dataclasses import replace
from decimal import Decimal

import sqlalchemy as sa

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.bulk_queries import supplier_source
from gorbusha.features.catalog.application.product_edits import ProductEdits
from gorbusha.features.catalog.domain.imports import ParsedRow, ParseResult
from gorbusha.features.catalog.domain.places import OfferPlace, PlaceKind
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.catalog.infrastructure.records import (
    CatalogAlias,
    CatalogProduct,
    PriceList,
    PriceListImport,
    ProductOffer,
)
from tests.features.catalog.test_import_writer import importer, seed_list
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

NAME = "MacBook Air 15 M5 24/512 Midnight"
CHEAP, DEAR = "Z1LW000RD", "Z1LW000W0"


def article(sku: str | None, price: str | None, stock: int = 2, country: str = "HK") -> ParsedRow:
    return ParsedRow(
        row=2,
        name=NAME,
        brand="Apple",
        sku=sku,
        price=None if price is None else Decimal(price),
        stock=stock,
        currency="RUB",
        storage=None,
        place=OfferPlace(PlaceKind.COUNTRY, code=country) if country else None,
    )


async def listed(db: DatabaseAccess, org: uuid.UUID) -> dict[str, tuple[uuid.UUID, int, int]]:
    """The market line of every SKU: its product, price and stock."""
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        rows = await session.scalars(sa.select(MarketListing))
        return {
            row.sku or "": (row.product_id, int(row.sale_price), row.stock or 0) for row in rows
        }


async def test_two_articles_of_one_name_are_two_lines_of_the_market(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = uuid.uuid4()
    _, _, price_id = await seed_list(db, org)
    rows = (
        article(CHEAP, "153800"),
        article(DEAR, "154400", 3),
        article("AE-1", "150000", 1, "AE"),
    )
    await importer(db)._write(org, price_id, ParseResult(rows, ()))

    market = await listed(db, org)
    assert market["AE-1"][1:] == (150000, 3)
    assert market[DEAR][1:] == (154400, 3)
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        price = await session.get(PriceList, price_id)
        offers = list(await session.scalars(sa.select(ProductOffer)))
    assert price is not None
    assert price.items_count == 3
    assert {offer.sku for offer in offers} == {CHEAP, DEAR, "AE-1"}
    assert len({offer.product_id for offer in offers}) == 2


async def test_the_next_file_finds_each_article_in_any_order(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = uuid.uuid4()
    _, _, price_id = await seed_list(db, org)
    service = importer(db)
    first = (article(CHEAP, "153800"), article(DEAR, "154400"))
    await service._write(org, price_id, ParseResult(first, ()))
    before = await listed(db, org)
    # Второй файл называет артикулы наоборот, третий продаёт только второй из них.
    turned = (article(DEAR, "155000"), article(CHEAP, "153000"))
    await service._write(org, price_id, ParseResult(turned, ()))
    after = await listed(db, org)
    assert {sku: line[0] for sku, line in after.items()} == {
        sku: line[0] for sku, line in before.items()
    }
    assert (after[DEAR][1], after[CHEAP][1]) == (155000, 153000)
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        assert [*await session.scalars(sa.select(CatalogAlias.product_id))] == [before[CHEAP][0]]

    await service._write(org, price_id, ParseResult((article(DEAR, "156000"),), ()))
    alone = await listed(db, org)
    assert alone == {DEAR: (before[DEAR][0], 156000, 2)}

    await service._write(org, price_id, ParseResult(turned, ()))
    assert {sku: line[0] for sku, line in (await listed(db, org)).items()} == {
        sku: line[0] for sku, line in before.items()
    }


async def test_a_repeated_row_is_named_in_the_report(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    org = uuid.uuid4()
    _, _, price_id = await seed_list(db, org)
    rows = (
        article(CHEAP, "153800"),
        replace(article(CHEAP, "153800", 30), row=3),
        replace(article(None, "150000"), row=4),
    )
    await importer(db)._write(org, price_id, ParseResult(rows, ()))
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        run = await session.scalar(sa.select(PriceListImport))
    assert run is not None
    assert run.stats == {"imported": 1, "skipped": 2, "rows": 3}
    assert [(item["row"], item["code"]) for item in run.errors] == [
        (3, "duplicate_sku"),
        (4, "duplicate_product"),
    ]


async def test_a_repeated_second_article_joins_its_own_product(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = uuid.uuid4()
    _, _, price_id = await seed_list(db, org)
    rows = (
        article(CHEAP, "153800"),
        replace(article(DEAR, "154400", 3), row=3),
        replace(article(DEAR, "154500", 5), row=4),
    )
    await importer(db)._write(org, price_id, ParseResult(rows, ()))

    assert {sku: line[1:] for sku, line in (await listed(db, org)).items()} == {
        CHEAP: (153800, 2),
        DEAR: (154400, 3),
    }
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        run = await session.scalar(sa.select(PriceListImport))
    assert run is not None
    assert [(item["row"], item["code"]) for item in run.errors] == [(4, "duplicate_sku")]


async def test_a_stock_list_without_countries_updates_each_article(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = uuid.uuid4()
    _, _, price_id = await seed_list(db, org)
    service = importer(db)
    rows = (article(CHEAP, "153800"), article(DEAR, "154400"), article("AE-1", "150000", 1, "AE"))
    await service._write(org, price_id, ParseResult(rows, ()))
    async with db.transactions.begin(TenancyScope(org_id=org)) as session:
        record = await session.get(PriceList, price_id)
        assert record is not None
        record.kind = "stock"
    stock = (
        article(CHEAP, None, 11, ""),
        article(DEAR, "154500", 12, ""),
        article("AE-1", "149000", 13, ""),
    )
    await service._write(org, price_id, ParseResult(stock, ()))
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        offers = {item.sku: item for item in await session.scalars(sa.select(ProductOffer))}
    assert {sku: (int(item.price), item.stock) for sku, item in offers.items()} == {
        CHEAP: (153800, 11),
        DEAR: (154500, 12),
        "AE-1": (149000, 13),
    }


async def test_an_article_keeps_its_own_key_when_it_is_renamed(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = uuid.uuid4()
    _, _, price_id = await seed_list(db, org)
    service = importer(db)
    rows = (article(CHEAP, "153800"), article(DEAR, "154400"))
    await service._write(org, price_id, ParseResult(rows, ()))
    products = (await listed(db, org))[DEAR][0]
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        key = await session.scalar(
            sa.select(CatalogProduct.key).where(CatalogProduct.id == products)
        )
    assert key == f"Apple|{NAME.casefold()}|#{DEAR.casefold()}"
    edits = ProductEdits(db.transactions, service._outbox)
    # Сохранение того же названия не упирается в ключ первого артикула.
    await edits.update(org, key, {"name": NAME, "color": "midnight"})
    await edits.update(org, key, {"name": "MacBook Air 15"})
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        renamed = await session.scalar(
            sa.select(CatalogProduct.key).where(CatalogProduct.id == products)
        )
    assert renamed == f"Apple|macbook air 15|#{DEAR.casefold()}"


async def test_the_bulk_catalogue_carries_every_position(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    """The cabinet counts these lines: as many as the import wrote, each with its own price."""
    del run_slot
    org = uuid.uuid4()
    _, _, price_id = await seed_list(db, org)
    rows = (article(CHEAP, "153800"), article(DEAR, "154400"), article("AE-1", "150000", 1, "AE"))
    await importer(db)._write(org, price_id, ParseResult(rows, ()))
    facts = (await supplier_source(db.transactions, org)).facts
    lines = [offer for item in facts.items for offer in item.offers]
    assert {(offer.sku, offer.country, int(offer.price), offer.stock) for offer in lines} == {
        (CHEAP, "HK", 153800, 2),
        (DEAR, "HK", 154400, 2),
        ("AE-1", "AE", 150000, 1),
    }
    assert facts.totals.offers == len(lines) == 3
