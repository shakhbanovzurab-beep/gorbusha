"""Writing parsed rows into products, offers and market listings (G1.2)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import sqlalchemy as sa

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.importer import PriceListImporter
from gorbusha.features.catalog.contracts.events import PriceChanged, PriceListUpdated
from gorbusha.features.catalog.domain.imports import ParsedRow, ParseResult
from gorbusha.features.catalog.domain.places import OfferPlace, PlaceKind
from gorbusha.features.catalog.infrastructure.records import (
    CatalogProduct,
    MarketListing,
    PriceList,
    PriceListImport,
    ProductOffer,
    Vendor,
)
from tests.harness.connections import fetch_rows
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


def row(name: str, price: str, *, brand: str = "Apple", stock: int = 5) -> ParsedRow:
    return ParsedRow(
        row=2,
        name=name,
        brand=brand,
        sku=f"sku-{name}",
        price=Decimal(price),
        stock=stock,
        currency="RUB",
        storage=None,
        place=None,
    )


def stock_row(name: str, stock: int) -> ParsedRow:
    return ParsedRow(
        row=2,
        name=name,
        brand="Apple",
        sku=f"sku-{name}",
        price=None,
        stock=stock,
        currency="RUB",
        storage=None,
        place=None,
    )


async def seed_list(
    homes: DatabaseAccess, org: uuid.UUID, *, kind: str = "price", vendor_name: str = "Acme"
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    user, vendor = uuid.uuid4(), uuid.uuid4()
    price_id = uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, user, org)) as session:
        session.add(
            Vendor(id=vendor, org_id=org, name=vendor_name, normalized_name=vendor_name.casefold())
        )
        await session.flush()
        session.add(
            PriceList(
                id=price_id,
                org_id=org,
                vendor_id=vendor,
                kind=kind,
                file_name="price.csv",
                file_key=f"transient/{price_id}.csv",
                file_size=10,
                status="processing",
                uploaded_at=datetime.now(UTC),
            )
        )
        session.add(PriceListImport(id=uuid.uuid4(), org_id=org, price_list_id=price_id))
    return user, vendor, price_id


def importer(homes: DatabaseAccess) -> PriceListImporter:
    outbox = EventOutbox(EventTypes([PriceListUpdated, PriceChanged]))
    return PriceListImporter(homes.transactions, {}, outbox)


async def test_a_price_list_creates_products_offers_and_listings(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = uuid.uuid4()
    _, _, price_id = await seed_list(homes, org)

    await importer(homes)._write(
        Home.RU,
        org,
        price_id,
        ParseResult((row("iPhone 15", "1000"), row("iPhone 16", "1200")), ()),
    )

    async with homes.transactions.begin(
        TenancyScope(Home.RU, org_id=org), read_only=True
    ) as session:
        price = await session.get(PriceList, price_id)
        products = list(await session.scalars(sa.select(CatalogProduct)))
        offers = list(await session.scalars(sa.select(ProductOffer)))
        listings = list(await session.scalars(sa.select(MarketListing)))
        run = await session.scalar(sa.select(PriceListImport))
        outbox = await session.scalar(sa.text("SELECT count(*) FROM outbox_messages"))

    assert price is not None
    assert (price.status, price.items_count, price.error_code) == ("ready", 2, None)
    assert {item.key for item in products} == {"Apple|iphone 15", "Apple|iphone 16"}
    assert {(item.price, item.stock) for item in offers} == {
        (Decimal("1000"), 5),
        (Decimal("1200"), 5),
    }
    assert {item.sale_price for item in listings} == {Decimal("1000"), Decimal("1200")}
    assert run is not None
    assert run.status == "ready"
    assert outbox == 1


async def test_a_product_keeps_one_offer_per_place(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = uuid.uuid4()
    _, _, price_id = await seed_list(homes, org)
    rows = (
        ParsedRow(
            row=2,
            name="iPhone 15",
            brand="Apple",
            sku=None,
            price=Decimal("1000"),
            stock=5,
            currency="RUB",
            storage=None,
            place=OfferPlace(PlaceKind.COUNTRY, code="IN"),
        ),
        ParsedRow(
            row=3,
            name="iPhone 15",
            brand="Apple",
            sku=None,
            price=Decimal("900"),
            stock=5,
            currency="RUB",
            storage=None,
            place=OfferPlace(PlaceKind.COUNTRY, code="AE"),
        ),
    )

    await importer(homes)._write(Home.RU, org, price_id, ParseResult(rows, ()))

    async with homes.transactions.begin(
        TenancyScope(Home.RU, org_id=org), read_only=True
    ) as session:
        offers = list(await session.scalars(sa.select(ProductOffer)))
        listing = await session.scalar(sa.select(MarketListing))

    assert {(offer.price, offer.place_code) for offer in offers} == {
        (Decimal("1000"), "IN"),
        (Decimal("900"), "AE"),
    }
    assert listing is not None
    assert listing.purchase_price == Decimal("900")


async def test_a_replacement_removes_the_previous_offers(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = uuid.uuid4()
    _, _, price_id = await seed_list(homes, org)
    service = importer(homes)

    await service._write(
        Home.RU,
        org,
        price_id,
        ParseResult((row("iPhone 15", "1000"), row("iPhone 16", "1200")), ()),
    )
    await service._write(Home.RU, org, price_id, ParseResult((row("iPhone 17", "1500"),), ()))

    async with homes.transactions.begin(
        TenancyScope(Home.RU, org_id=org), read_only=True
    ) as session:
        offers = list(await session.scalars(sa.select(ProductOffer)))
        listings = list(await session.scalars(sa.select(MarketListing)))

    assert [item.sku for item in offers] == ["sku-iPhone 17"]
    assert [item.sku for item in listings] == ["sku-iPhone 17"]


async def test_a_stock_list_updates_the_existing_offer(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = uuid.uuid4()
    _, vendor, price_id = await seed_list(homes, org)
    service = importer(homes)
    await service._write(Home.RU, org, price_id, ParseResult((row("iPhone 15", "1000"),), ()))
    stock_id = uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, org_id=org)) as session:
        session.add(
            PriceList(
                id=stock_id,
                org_id=org,
                vendor_id=vendor,
                kind="stock",
                file_name="stock.csv",
                file_key=f"transient/{stock_id}.csv",
                file_size=10,
                status="processing",
                uploaded_at=datetime.now(UTC),
            )
        )
        session.add(PriceListImport(id=uuid.uuid4(), org_id=org, price_list_id=stock_id))

    await service._write(
        Home.RU,
        org,
        stock_id,
        ParseResult((stock_row("iPhone 15", 9),), ()),
    )

    async with homes.transactions.begin(
        TenancyScope(Home.RU, org_id=org), read_only=True
    ) as session:
        offer = await session.scalar(sa.select(ProductOffer))
        listing = await session.scalar(sa.select(MarketListing))

    assert offer is not None
    assert offer.stock == 9
    assert listing is not None
    assert (listing.stock, listing.sale_price) == (9, Decimal("1000"))


async def test_a_changed_price_writes_an_event(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    org = uuid.uuid4()
    _, _, price_id = await seed_list(homes, org)
    service = importer(homes)
    await service._write(Home.RU, org, price_id, ParseResult((row("iPhone 15", "1000"),), ()))
    await service._write(Home.RU, org, price_id, ParseResult((row("iPhone 15", "1200"),), ()))

    rows = await fetch_rows(
        run_slot.claimed.connections[Home.RU],
        "SELECT payload FROM outbox_messages WHERE event_type = 'catalog.price.changed'",
    )

    assert len(rows) == 1
    assert Decimal(str(rows[0]["payload"]["new_sale"])) == Decimal("1200")
    assert Decimal(str(rows[0]["payload"]["old_sale"])) == Decimal("1000")


async def test_two_vendors_spellings_join_one_product_and_the_cheapest_wins(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org = uuid.uuid4()
    _, _, first_list = await seed_list(homes, org)
    _, _, second_list = await seed_list(homes, org, vendor_name="Beta")
    service = importer(homes)

    await service._write(
        Home.RU,
        org,
        first_list,
        ParseResult((row("iPhone 15 128Gb Black", "1000"),), ()),
    )
    await service._write(
        Home.RU,
        org,
        second_list,
        ParseResult((row("15 128GB Black", "900"),), ()),
    )

    async with homes.transactions.begin(
        TenancyScope(Home.RU, org_id=org), read_only=True
    ) as session:
        products = list(await session.scalars(sa.select(CatalogProduct)))
        offers = list(await session.scalars(sa.select(ProductOffer)))
        listing = await session.scalar(sa.select(MarketListing))
        aliases = list(
            await session.scalars(sa.text("SELECT normalized FROM catalog_product_aliases"))
        )

    assert len(products) == 1
    assert {offer.price for offer in offers} == {Decimal("1000"), Decimal("900")}
    assert listing is not None
    assert listing.purchase_price == Decimal("900")
    assert set(aliases) == {"iphone 15 128gb black", "15 128gb black"}
