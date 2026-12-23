"""Stock and prices stay right across recomputes, re-imports, large lists and races."""

import asyncio
import uuid
from decimal import Decimal

import pytest
import sqlalchemy as sa

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.listing_rebuild import recompute_listings
from gorbusha.features.catalog.application.market_stock import MarketStockService
from gorbusha.features.catalog.application.open_catalog import OpenCatalogService
from gorbusha.features.catalog.application.price_lists import PriceLists
from gorbusha.features.catalog.domain.imports import ParseResult
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.catalog.infrastructure.records import ProductOffer
from tests.features.catalog.catalog_seats import QueuedTasks, catalog_outbox
from tests.features.catalog.test_import_writer import importer, row, seed_list
from tests.harness.database_access import DatabaseAccess

LARGE_LIST = 6_000
SETTLE_SECONDS = 0.3


async def listing(db: DatabaseAccess, org: uuid.UUID, name: str = "Phone") -> MarketListing:
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        found = await session.scalar(
            sa.select(MarketListing).where(MarketListing.org_id == org, MarketListing.name == name)
        )
    assert found is not None
    return found


async def test_a_delivered_quantity_does_not_come_back_with_a_recompute(
    db: DatabaseAccess,
) -> None:
    org = uuid.uuid4()
    _, _, price_id = await seed_list(db, org)
    await importer(db)._write(org, price_id, ParseResult((row("Phone", "1000", stock=10),), ()))
    product = (await listing(db, org)).product_id
    market = MarketStockService(db.transactions, PortDirectory())
    await market.reserve(org, {product: 3})
    await market.consume(org, {product: 3})
    assert (await listing(db, org)).stock == 7

    async with db.transactions.begin(TenancyScope(org_id=org)) as session:
        await recompute_listings(session, org, {product}, catalog_outbox())

    after = await listing(db, org)
    assert (after.stock, after.reserved_stock) == (7, 0)


async def test_a_list_longer_than_one_statement_holds_is_imported(db: DatabaseAccess) -> None:
    org = uuid.uuid4()
    _, _, price_id = await seed_list(db, org)
    rows = tuple(row(f"Cable {number} m", "100") for number in range(LARGE_LIST))

    await importer(db)._write(org, price_id, ParseResult(rows, ()))

    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        count = await session.scalar(
            sa.select(sa.func.count()).select_from(MarketListing).where(MarketListing.org_id == org)
        )
    assert count == LARGE_LIST


async def test_a_recompute_waits_for_a_running_import_and_reads_its_offers(
    db: DatabaseAccess,
) -> None:
    org = uuid.uuid4()
    _, _, price_id = await seed_list(db, org)
    await importer(db)._write(org, price_id, ParseResult((row("Phone", "1000"),), ()))
    product = (await listing(db, org)).product_id
    changed, release = asyncio.Event(), asyncio.Event()

    async def import_run() -> None:
        async with db.transactions.begin(TenancyScope(org_id=org)) as session:
            await recompute_listings(session, org, {product}, catalog_outbox())
            await session.execute(
                sa.update(ProductOffer)
                .where(ProductOffer.org_id == org)
                .values(price=Decimal("900"))
            )
            changed.set()
            await release.wait()
            await recompute_listings(session, org, {product}, catalog_outbox())

    async def markup_run() -> None:
        await changed.wait()
        async with db.transactions.begin(TenancyScope(org_id=org)) as session:
            await recompute_listings(session, org, {product}, catalog_outbox())

    async with asyncio.TaskGroup() as group:
        group.create_task(import_run())
        group.create_task(markup_run())
        await changed.wait()
        await asyncio.sleep(SETTLE_SECONDS)
        release.set()

    assert (await listing(db, org)).purchase_price == Decimal("900")


async def test_a_reservation_survives_the_product_leaving_the_list_and_coming_back(
    db: DatabaseAccess,
) -> None:
    org = uuid.uuid4()
    _, _, price_id = await seed_list(db, org)
    writer = importer(db)
    await writer._write(org, price_id, ParseResult((row("Phone", "1000", stock=5),), ()))
    product = (await listing(db, org)).product_id
    market = MarketStockService(db.transactions, PortDirectory())
    await market.reserve(org, {product: 4})

    await writer._write(org, price_id, ParseResult((row("Tablet", "2000"),), ()))
    gone = await listing(db, org)
    await writer._write(org, price_id, ParseResult((row("Phone", "1000", stock=5),), ()))
    back = await listing(db, org)

    assert (gone.stock, gone.reserved_stock) == (0, 4)
    assert (back.stock, back.reserved_stock) == (5, 4)
    with pytest.raises(AppError) as raised:
        await market.reserve(org, {product: 2})
    assert raised.value.code == "stock_unavailable"


@pytest.mark.parametrize("ending", ["release", "consume"])
async def test_a_held_product_leaves_the_market_when_its_last_order_ends(
    db: DatabaseAccess, ending: str
) -> None:
    org = uuid.uuid4()
    _, _, price_id = await seed_list(db, org)
    await importer(db)._write(org, price_id, ParseResult((row("Phone", "1000", stock=5),), ()))
    product = (await listing(db, org)).product_id
    market = MarketStockService(db.transactions, PortDirectory())
    await market.reserve(org, {product: 4})
    await PriceLists(db.transactions, PortDirectory(), QueuedTasks(), catalog_outbox()).delete(
        org, price_id
    )
    assert (await listing(db, org)).reserved_stock == 4

    await getattr(market, ending)(org, {product: 4})

    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        left = await session.scalar(sa.select(MarketListing.id).where(MarketListing.org_id == org))
    assert left is None


async def test_a_delivery_takes_the_offer_on_sale_first_and_then_the_others(
    db: DatabaseAccess,
) -> None:
    org = uuid.uuid4()
    lists = [(await seed_list(db, org, vendor_name=name))[2] for name in ("Cheap", "Dear")]
    writer = importer(db)
    for price_id, price, stock in zip(lists, ("1000", "1100"), (2, 6), strict=True):
        await writer._write(org, price_id, ParseResult((row("Phone", price, stock=stock),), ()))
    product = (await listing(db, org)).product_id
    market = MarketStockService(db.transactions, PortDirectory())
    await market.reserve(org, {product: 5})

    await market.consume(org, {product: 5})

    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        left = list(
            await session.scalars(
                sa.select(ProductOffer.stock)
                .where(ProductOffer.org_id == org)
                .order_by(ProductOffer.price)
            )
        )
    assert left == [0, 3]
    assert (await listing(db, org)).stock == 3


async def test_an_sku_offered_twice_gets_the_stock_it_was_set_to(db: DatabaseAccess) -> None:
    org = uuid.uuid4()
    writer = importer(db)
    for name, price in (("Cheap", "1000"), ("Dear", "1100")):
        _, _, price_id = await seed_list(db, org, vendor_name=name)
        await writer._write(org, price_id, ParseResult((row("Phone", price, stock=2),), ()))

    changed = await OpenCatalogService(db.transactions, catalog_outbox()).set_stock(
        org, "sku-Phone", 7
    )

    assert changed.stock == 7
    assert (await listing(db, org)).stock == 7
