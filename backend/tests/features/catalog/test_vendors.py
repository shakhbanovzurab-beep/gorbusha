"""Vendors created from the price-list form (G1.2)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.vendor_reads import VendorReads
from gorbusha.features.catalog.application.vendors import Vendors
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.catalog.infrastructure.records import CatalogProduct, PriceList, ProductOffer
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.features.catalog.catalog_seats import catalog_outbox
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def seed(db: DatabaseAccess) -> tuple[uuid.UUID, uuid.UUID]:
    user, org = uuid.uuid4(), uuid.uuid4()
    async with db.transactions.begin(TenancyScope(user, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"vendors-{org.hex[:8]}",
                name="Vendors",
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
    return user, org


async def test_a_vendor_is_created_with_a_clean_name_and_listed(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    _, org = await seed(db)
    vendors = Vendors(db.transactions, catalog_outbox())

    created = await vendors.create(org, "  ТехноЛайн   Плюс ")

    assert created.name == "ТехноЛайн Плюс"
    assert [item.name for item in await VendorReads(db.transactions).list(org)] == [
        "ТехноЛайн Плюс"
    ]


async def test_a_duplicate_normalized_name_is_a_conflict(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    _, org = await seed(db)
    vendors = Vendors(db.transactions, catalog_outbox())
    await vendors.create(org, "ТехноЛайн")

    with pytest.raises(AppError) as raised:
        await vendors.create(org, " технолайн ")

    assert raised.value.code == "vendor_exists"


async def test_a_vendor_is_renamed_and_the_new_name_must_stay_unique(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    _, org = await seed(db)
    vendors = Vendors(db.transactions, catalog_outbox())
    first = await vendors.create(org, "ТехноЛайн")
    await vendors.create(org, "Аква")

    renamed = await vendors.rename(org, first.id, "  ТехноЛайн   Про ")

    assert renamed.name == "ТехноЛайн Про"
    with pytest.raises(AppError) as raised:
        await vendors.rename(org, first.id, "аква")
    assert raised.value.code == "vendor_exists"


async def test_deleting_a_vendor_takes_its_price_lists_and_keeps_shared_products(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    _, org = await seed(db)
    vendors = Vendors(db.transactions, catalog_outbox())
    first = await vendors.create(org, "ТехноЛайн")
    second = await vendors.create(org, "Аква")
    now = datetime.now(UTC)
    shared, only_first = uuid.uuid4(), uuid.uuid4()
    lists = (uuid.uuid4(), uuid.uuid4())
    async with db.transactions.begin(TenancyScope(org_id=org)) as session:
        for vendor_id, list_id in zip((first.id, second.id), lists, strict=True):
            session.add(
                PriceList(
                    id=list_id,
                    org_id=org,
                    vendor_id=vendor_id,
                    kind="price",
                    file_name="price.csv",
                    file_key=str(list_id),
                    file_size=10,
                    status="ready",
                    uploaded_at=now,
                )
            )
        for product_id, key, name in (
            (shared, "Apple|iphone 15", "iPhone 15"),
            (only_first, "Apple|iphone 14", "iPhone 14"),
        ):
            session.add(
                CatalogProduct(
                    id=product_id,
                    org_id=org,
                    key=key,
                    name=name,
                    brand="Apple",
                    category="phones",
                )
            )
        for product_id, vendor_id, list_id, price in (
            (shared, first.id, lists[0], Decimal("100")),
            (shared, second.id, lists[1], Decimal("120")),
            (only_first, first.id, lists[0], Decimal("200")),
        ):
            session.add(
                ProductOffer(
                    id=uuid.uuid4(),
                    org_id=org,
                    product_id=product_id,
                    vendor_id=vendor_id,
                    price_list_id=list_id,
                    price=price,
                    stock=1,
                    uploaded_at=now,
                )
            )

    found = {item.name: item for item in await VendorReads(db.transactions).list(org)}
    assert (found["ТехноЛайн"].price_lists, found["ТехноЛайн"].products) == (1, 2)
    assert (found["ТехноЛайн"].offers, found["ТехноЛайн"].last_uploaded_at) == (2, now)

    await vendors.delete(org, first.id)

    assert [item.name for item in await VendorReads(db.transactions).list(org)] == ["Аква"]
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        assert await session.get(CatalogProduct, only_first) is None
        assert await session.get(CatalogProduct, shared) is not None
        listing = await session.scalar(
            select(MarketListing).where(MarketListing.product_id == shared)
        )
        assert listing is not None
        assert listing.purchase_price == Decimal("120")
        assert (
            await session.scalar(
                select(func.count(PriceList.id)).where(PriceList.vendor_id == first.id)
            )
            == 0
        )
