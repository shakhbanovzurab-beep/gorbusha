"""A supplier's chosen offer per country (the price-list overlap tool)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import select

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.catalog_reads import CatalogReads
from gorbusha.features.catalog.application.importer import PriceListImporter
from gorbusha.features.catalog.application.open_catalog import OpenCatalogService
from gorbusha.features.catalog.application.product_edits import ProductEdits
from gorbusha.features.catalog.contracts.events import PriceChanged, PriceListUpdated
from gorbusha.features.catalog.domain.imports import ParsedRow, ParseResult
from gorbusha.features.catalog.domain.places import OfferPlace, PlaceKind
from gorbusha.features.catalog.infrastructure.records import (
    CatalogProduct,
    PriceList,
    PriceListImport,
    ProductOffer,
    Vendor,
)
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.features.catalog.catalog_seats import catalog_outbox
from tests.features.catalog.intake_bench import code_reader
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot
from tests.support.unused_objects import UNUSED_OBJECTS

KEY = "Apple|iphone 15"


def row(name: str, brand: str, price: str, sku: str, country: str) -> ParsedRow:
    return ParsedRow(
        row=2,
        name=name,
        brand=brand,
        sku=sku,
        price=Decimal(price),
        stock=5,
        currency="RUB",
        storage=None,
        place=OfferPlace(PlaceKind.COUNTRY, code=country),
    )


async def seed(
    db: DatabaseAccess,
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, tuple[uuid.UUID, uuid.UUID]]:
    org, user = uuid.uuid4(), uuid.uuid4()
    vendors = (uuid.uuid4(), uuid.uuid4())
    lists = (uuid.uuid4(), uuid.uuid4())
    async with db.transactions.begin(TenancyScope(user, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"countries-{org.hex[:8]}",
                name="Countries",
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
                row("iPhone 15", "Apple", "1000", "A-JP", "JP"),
                row("iPhone 15", "Apple", "1100", "A-AE", "AE"),
            ),
            (),
        ),
    )
    await importer._write(
        org,
        lists[1],
        ParseResult(
            (
                row("iPhone 15", "Apple", "900", "B-JP", "JP"),
                row("iPhone 15", "Apple", "950", "B-AE", "AE"),
            ),
            (),
        ),
    )
    async with db.transactions.begin(TenancyScope(user, org)) as session:
        product_id = await session.scalar(
            select(CatalogProduct.id).where(CatalogProduct.org_id == org, CatalogProduct.key == KEY)
        )
    assert product_id is not None
    return org, user, product_id, lists


async def test_each_country_keeps_its_own_chosen_supplier(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org, _user, product_id, lists = await seed(db)
    preferences = {"JP": str(lists[1]), "AE": str(lists[0])}

    await ProductEdits(db.transactions, catalog_outbox()).update(
        org, KEY, {"country_preferences": preferences}
    )

    detail = await CatalogReads(db.transactions).product(org, KEY)
    assert detail.country_preferences == preferences

    catalog = OpenCatalogService(db.transactions, catalog_outbox())
    japan = await catalog.offer(org, product_id, "JP")
    emirates = await catalog.offer(org, product_id, "AE")

    assert japan is not None
    assert japan.price == Decimal("900")
    assert emirates is not None
    assert emirates.price == Decimal("1100")


async def test_an_offer_can_change_its_country_and_supplier(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org, user, product_id, _lists = await seed(db)
    async with db.transactions.begin(TenancyScope(user, org)) as session:
        offer_id = await session.scalar(
            select(ProductOffer.id)
            .where(ProductOffer.product_id == product_id)
            .order_by(ProductOffer.price)
            .limit(1)
        )
        target_vendor = await session.scalar(
            select(Vendor.id).where(Vendor.org_id == org, Vendor.name == "Vendor 1")
        )
    assert offer_id is not None
    assert target_vendor is not None

    key = await ProductEdits(db.transactions, catalog_outbox()).update_offer(
        org, offer_id, {"country": "US", "vendor_id": target_vendor}
    )
    detail = await CatalogReads(db.transactions).product(org, key)
    updated = next(offer for offer in detail.offers if offer.id == offer_id)

    assert updated.country == "US"
    assert updated.vendor_id == target_vendor


async def test_an_offer_line_changes_its_price_stock_and_sku(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org, user, product_id, _lists = await seed(db)
    async with db.transactions.begin(TenancyScope(user, org)) as session:
        offer_id = await session.scalar(
            select(ProductOffer.id).where(ProductOffer.product_id == product_id).limit(1)
        )
    assert offer_id is not None
    edits = ProductEdits(db.transactions, catalog_outbox())

    await edits.update_offer(org, offer_id, {"price": "777.50", "stock": 4, "sku": " MYE73 "})
    async with db.transactions.begin(TenancyScope(user, org)) as session:
        offer = await session.get(ProductOffer, offer_id)
        assert offer is not None
        assert (offer.price, offer.stock, offer.sku) == (Decimal("777.50"), 4, "MYE73")

    await edits.update_offer(org, offer_id, {"stock": None, "sku": ""})
    async with db.transactions.begin(TenancyScope(user, org)) as session:
        offer = await session.get(ProductOffer, offer_id)
        assert offer is not None
        assert (offer.stock, offer.sku) == (None, None)

    with pytest.raises(AppError):
        await edits.update_offer(org, offer_id, {"price": "0"})
