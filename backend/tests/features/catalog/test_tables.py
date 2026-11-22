"""The catalogue tables and their account isolation (G1.1)."""

import uuid
from decimal import Decimal

import pytest
import sqlalchemy as sa
from sqlalchemy import exc

from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.infrastructure.records import (
    CatalogProduct,
    MarketListing,
    PriceList,
    Vendor,
)
from tests.harness.connections import fetch_value
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

TABLES = (
    "vendors",
    "price_lists",
    "price_list_imports",
    "catalog_products",
    "product_offers",
    "markup_rules",
    "markup_overrides",
    "market_listings",
)


async def test_the_catalogue_tables_exist_in_both_homes(run_slot: RunSlot) -> None:
    for home in Home:
        for table in TABLES:
            exists = await fetch_value(
                run_slot.claimed.connections[home],
                "SELECT to_regclass(%s) IS NOT NULL",
                (f"public.{table}",),
            )
            assert exists is True, (home, table)


async def test_a_foreign_account_cannot_read_or_write_catalogue_rows(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user, mine, theirs = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    vendor = uuid.uuid4()
    product = uuid.uuid4()
    price_list = uuid.uuid4()

    async with homes.transactions.begin(TenancyScope(Home.RU, user, mine)) as session:
        session.add(Vendor(id=vendor, org_id=mine, name="Mine", normalized_name="mine"))
        session.add(
            CatalogProduct(
                id=product,
                org_id=mine,
                key="Acme|phone",
                name="Phone",
                brand="Acme",
                category="phones",
            )
        )
        await session.flush()
        session.add(
            PriceList(
                id=price_list,
                org_id=mine,
                vendor_id=vendor,
                file_name="price.xlsx",
                file_key="prices/price.xlsx",
            )
        )
        await session.flush()
        session.add(
            MarketListing(
                id=uuid.uuid4(),
                org_id=mine,
                product_id=product,
                best_offer_id=uuid.uuid4(),
                name="Phone",
                brand="Acme",
                purchase_price=Decimal("1000"),
                sale_price=Decimal("1200"),
                category="phones",
            )
        )

    async with homes.transactions.begin(
        TenancyScope(Home.RU, user, mine), read_only=True
    ) as session:
        assert [row.name for row in await session.scalars(sa.select(Vendor))] == ["Mine"]
        assert [row.key for row in await session.scalars(sa.select(CatalogProduct))] == [
            "Acme|phone"
        ]

    async with homes.transactions.begin(
        TenancyScope(Home.RU, user, theirs), read_only=True
    ) as session:
        assert list(await session.scalars(sa.select(Vendor))) == []
        assert list(await session.scalars(sa.select(CatalogProduct))) == []
        assert list(await session.scalars(sa.select(MarketListing))) == []

    with pytest.raises(exc.ProgrammingError, match="row-level security"):
        async with homes.transactions.begin(TenancyScope(Home.RU, user, mine)) as session:
            session.add(
                Vendor(id=uuid.uuid4(), org_id=theirs, name="Theirs", normalized_name="theirs")
            )


async def test_the_product_key_is_unique_inside_one_account(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user, mine, theirs = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()

    async with homes.transactions.begin(TenancyScope(Home.EU, user, mine)) as session:
        session.add(
            CatalogProduct(
                id=uuid.uuid4(),
                org_id=mine,
                key="Acme|phone",
                name="Phone",
                brand="Acme",
                category="phones",
            )
        )
    with pytest.raises(exc.IntegrityError):
        async with homes.transactions.begin(TenancyScope(Home.EU, user, mine)) as session:
            session.add(
                CatalogProduct(
                    id=uuid.uuid4(),
                    org_id=mine,
                    key="Acme|phone",
                    name="Phone copy",
                    brand="Acme",
                    category="phones",
                )
            )

    async with homes.transactions.begin(TenancyScope(Home.EU, user, theirs)) as session:
        session.add(
            CatalogProduct(
                id=uuid.uuid4(),
                org_id=theirs,
                key="Acme|phone",
                name="Phone",
                brand="Acme",
                category="phones",
            )
        )


async def test_a_negative_price_is_refused(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    user, org = uuid.uuid4(), uuid.uuid4()
    vendor = uuid.uuid4()
    product = uuid.uuid4()
    price_list = uuid.uuid4()

    async with homes.transactions.begin(TenancyScope(Home.RU, user, org)) as session:
        session.add(Vendor(id=vendor, org_id=org, name="Acme", normalized_name="acme"))
        session.add(
            CatalogProduct(
                id=product,
                org_id=org,
                key="Acme|phone",
                name="Phone",
                brand="Acme",
                category="phones",
            )
        )
        await session.flush()
        session.add(
            PriceList(
                id=price_list,
                org_id=org,
                vendor_id=vendor,
                file_name="price.xlsx",
                file_key="prices/price.xlsx",
            )
        )
    with pytest.raises(exc.IntegrityError):
        async with homes.transactions.begin(TenancyScope(Home.RU, user, org)) as session:
            session.add(
                MarketListing(
                    id=uuid.uuid4(),
                    org_id=org,
                    product_id=product,
                    best_offer_id=uuid.uuid4(),
                    name="Phone",
                    brand="Acme",
                    purchase_price=Decimal("-1"),
                    sale_price=Decimal("0"),
                    category="phones",
                )
            )
