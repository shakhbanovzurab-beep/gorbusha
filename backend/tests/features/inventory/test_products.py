"""The store assortment over its delivered orders and paid sales (G11.1)."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
import sqlalchemy as sa
from sqlalchemy import exc

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.assortment import AssortmentFilters
from gorbusha.features.inventory.application.markup import StoreMarkups
from gorbusha.features.inventory.application.products import PurchaseSettings, StoreProducts
from gorbusha.features.inventory.application.storefront import StoreAssortmentReader
from gorbusha.features.inventory.domain.products import ManualDraft, ProductPatch
from gorbusha.features.inventory.infrastructure.records import StoreProduct
from gorbusha.features.orders.contracts.inventory import STORE_PURCHASES
from gorbusha.features.orders.infrastructure.inventory_reader import STORE_PURCHASES_READER
from gorbusha.features.orders.infrastructure.records import Order, OrderItem
from gorbusha.features.sales.contracts.inventory import STORE_SALES
from gorbusha.features.sales.infrastructure.inventory_reader import STORE_SALES_READER
from gorbusha.features.sales.infrastructure.records import Sale, SaleItem
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.harness.database_access import DatabaseAccess


async def seed(homes: DatabaseAccess) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    store_user, store, supplier, product = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    now = datetime.now(UTC)
    async with homes.transactions.begin(TenancyScope(Home.RU, store_user, store)) as session:
        session.add(
            Organization(
                id=store,
                slug=f"store-{store.hex[:8]}",
                name="Магазин",
                kind="store",
                created_by=store_user,
            )
        )
        await session.flush()
        session.add(
            Membership(
                id=uuid.uuid4(),
                org_id=store,
                user_id=store_user,
                role="owner",
                job_title="head",
            )
        )
        order = Order(
            id=uuid.uuid4(),
            number="ЗК-10001",
            org_id=store,
            supplier_org_id=supplier,
            store_name="Магазин",
            supplier_name="Поставщик",
            status="delivered",
            source="cabinet",
            payment="paid",
            delivery="courier",
            created_at=now,
            updated_at=now,
        )
        session.add(order)
        await session.flush()
        session.add(
            OrderItem(
                id=uuid.uuid4(),
                order_id=order.id,
                org_id=store,
                supplier_org_id=supplier,
                product_id=product,
                name="Phone",
                sku="A-1",
                quantity=2,
                price=Decimal("1000"),
                cost=Decimal("900"),
                currency="RUB",
                created_at=now,
            )
        )
        sale = Sale(
            id=uuid.uuid4(),
            org_id=store,
            number="ПР-10001",
            channel="site",
            status="paid",
            customer="Анна",
            total=Decimal("1500"),
            cost=Decimal("1000"),
            margin=Decimal("500"),
            occurred_at=now,
            created_at=now,
            updated_at=now,
        )
        session.add(sale)
        await session.flush()
        session.add(
            SaleItem(
                id=uuid.uuid4(),
                sale_id=sale.id,
                org_id=store,
                sku="A-1",
                name="Phone",
                quantity=1,
                price=Decimal("1500"),
                cost=Decimal("1000"),
                created_at=now,
            )
        )
    return store, store_user, product


def markups(homes: DatabaseAccess) -> StoreMarkups:
    return StoreMarkups(homes.transactions)


def products(homes: DatabaseAccess) -> StoreProducts:
    directory = PortDirectory()
    directory.install(
        [
            STORE_PURCHASES.bind(STORE_PURCHASES_READER),
            STORE_SALES.bind(STORE_SALES_READER),
        ]
    )
    return StoreProducts(homes.transactions, directory)


async def test_the_bought_product_carries_stock_cost_and_the_latest_purchase(
    homes: DatabaseAccess,
) -> None:
    store, _, product = await seed(homes)
    page = await products(homes).list(Home.RU, store, AssortmentFilters())

    assert page.totals.count == 1
    item = page.items[0]
    assert item.product_id == product
    assert item.purchased == 2
    assert item.sold == 1
    assert item.stock == 1
    assert item.purchase_price == Decimal("1000")
    assert item.retail_price is None


async def test_a_manual_item_is_created_with_its_own_stock_and_prices(
    homes: DatabaseAccess,
) -> None:
    store, _, _ = await seed(homes)
    service = products(homes)

    facts = await service.create_manual(
        Home.RU,
        store,
        ManualDraft(
            sku="B-2",
            name="Case",
            supplier_name="Склад",
            purchase_price=Decimal("100"),
            retail_price=Decimal("300"),
            stock=5,
        ),
    )

    assert facts.sku == "B-2"
    page = await service.list(Home.RU, store, AssortmentFilters())
    manual = next(item for item in page.items if item.sku == "B-2")
    assert manual.stock == 5
    assert manual.source == "manual"


async def test_purchase_settings_add_a_retail_price_and_a_stock_correction(
    homes: DatabaseAccess,
) -> None:
    store, _, product = await seed(homes)
    service = products(homes)

    await service.set_purchase_settings(
        Home.RU,
        store,
        product,
        PurchaseSettings(retail_price=Decimal("1300"), stock_adjustment=2, category="phones"),
    )
    page = await service.list(Home.RU, store, AssortmentFilters())

    item = page.items[0]
    assert item.retail_price == Decimal("1300")
    assert item.stock_adjustment == 2
    assert item.stock == 3
    assert item.category == "phones"


async def test_a_manual_item_can_be_edited_and_deleted(homes: DatabaseAccess) -> None:
    store, _, _ = await seed(homes)
    service = products(homes)
    facts = await service.create_manual(Home.RU, store, ManualDraft("B-2", "Case", stock=1))

    await service.update(
        Home.RU,
        store,
        facts.id,
        ProductPatch(
            provided=frozenset({"retail_price", "stock_adjustment"}),
            retail_price=Decimal("400"),
            stock_adjustment=3,
        ),
    )
    page = await service.list(Home.RU, store, AssortmentFilters())
    manual = next(item for item in page.items if item.sku == "B-2")
    assert manual.retail_price == Decimal("400")
    assert manual.stock == 3

    await service.delete(Home.RU, store, facts.id)
    page = await service.list(Home.RU, store, AssortmentFilters())
    assert all(item.sku != "B-2" for item in page.items)


async def test_a_manual_sku_cannot_repeat_a_bought_sku(homes: DatabaseAccess) -> None:
    store, _, _ = await seed(homes)

    with pytest.raises(AppError) as raised:
        await products(homes).create_manual(Home.RU, store, ManualDraft("a-1", "Phone"))

    assert raised.value.code == "store_product_sku_taken"


async def test_a_foreign_store_cannot_read_or_write_these_products(
    homes: DatabaseAccess,
) -> None:
    store, user, _ = await seed(homes)
    other_user, other = uuid.uuid4(), uuid.uuid4()
    now = datetime.now(UTC)
    row_id = uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, user, store)) as session:
        session.add(
            StoreProduct(
                id=row_id,
                org_id=store,
                sku="B-2",
                name="Case",
                stock_adjustment=1,
                manual=True,
                created_at=now,
                updated_at=now,
            )
        )

    async with homes.transactions.begin(
        TenancyScope(Home.RU, other_user, other), read_only=True
    ) as session:
        assert list(await session.scalars(sa.select(StoreProduct))) == []

    with pytest.raises(exc.ProgrammingError, match="row-level security"):
        async with homes.transactions.begin(TenancyScope(Home.RU, user, store)) as session:
            session.add(
                StoreProduct(
                    id=uuid.uuid4(),
                    org_id=other,
                    sku="B-3",
                    name="Case",
                    stock_adjustment=1,
                    manual=True,
                    created_at=now,
                    updated_at=now,
                )
            )


async def test_the_storefront_only_shows_priced_items_in_stock(homes: DatabaseAccess) -> None:
    store, _, product = await seed(homes)
    service = products(homes)
    reader = StoreAssortmentReader(service)
    await service.set_purchase_settings(
        Home.RU,
        store,
        product,
        PurchaseSettings(retail_price=Decimal("1500"), stock_adjustment=0),
    )

    page = await reader.storefront(Home.RU, store)
    single = await reader.by_ref(Home.RU, store, str(product))
    filtered = await reader.storefront(Home.RU, store, query="phone до 2000")
    missing = await reader.storefront(Home.RU, store, query="samsung")

    assert [item.name for item in page.items] == ["Phone"]
    assert page.items[0].price == Decimal("1500")
    assert page.items[0].stock == 1
    assert single is not None
    assert single.ref == str(product)
    assert [item.name for item in filtered.items] == ["Phone"]
    assert missing.items == ()
