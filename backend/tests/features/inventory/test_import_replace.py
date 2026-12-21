"""Replacing a store's price list keeps existing categories and updates prices."""

from decimal import Decimal
from typing import cast
from uuid import UUID

from redis.asyncio import Redis

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.contracts.price_lists import PRICE_LIST_READER
from gorbusha.features.inventory.application.assortment import AssortmentFilters
from gorbusha.features.inventory.application.categories import StoreCategories
from gorbusha.features.inventory.application.imports import ImportOptions, StoreProductImports
from gorbusha.features.inventory.application.products import StoreProducts
from gorbusha.features.inventory.contracts.prices import STORE_PRICE_LISTENER, ProductPriceChange
from gorbusha.features.inventory.domain.products import ProductPatch
from gorbusha.features.inventory.infrastructure.import_jobs import ImportJobs
from gorbusha.features.orders.contracts.inventory import STORE_PURCHASES
from gorbusha.features.orders.infrastructure.inventory_reader import STORE_PURCHASES_READER
from gorbusha.features.sales.contracts.inventory import STORE_SALES
from gorbusha.features.sales.infrastructure.inventory_reader import STORE_SALES_READER
from tests.features.catalog.intake_bench import code_reader
from tests.features.inventory.test_imports import Jobs, Tasks, services
from tests.features.inventory.test_products import seed
from tests.harness.database_access import DatabaseAccess
from tests.support.unused_objects import UNUSED_OBJECTS


class Listener:
    """Records the price changes the inventory slice announces."""

    def __init__(self) -> None:
        self.seen: list[tuple[UUID, tuple[ProductPriceChange, ...]]] = []

    async def product_prices_changed(
        self, org_id: UUID, changes: tuple[ProductPriceChange, ...]
    ) -> None:
        self.seen.append((org_id, changes))


def imports_with(
    db: DatabaseAccess, listener: Listener
) -> tuple[StoreProductImports, PortDirectory]:
    directory = PortDirectory()
    directory.install(
        [
            STORE_PURCHASES.bind(STORE_PURCHASES_READER),
            STORE_SALES.bind(STORE_SALES_READER),
            PRICE_LIST_READER.bind(code_reader()),
            STORE_PRICE_LISTENER.bind(listener),
        ]
    )
    imports = StoreProductImports(
        db.transactions,
        directory,
        (UNUSED_OBJECTS, ImportJobs(cast("Redis", Jobs()))),
        Tasks(),
    )
    return imports, directory


async def test_a_replace_import_replaces_manual_goods_and_keeps_existing_categories(
    db: DatabaseAccess,
) -> None:
    store, _, bought_product = await seed(db)
    listener = Listener()
    imports, directory = imports_with(db, listener)
    categories = StoreCategories(db.transactions, directory)
    products = StoreProducts(db.transactions, directory)
    await categories.create(store, "Смартфоны")
    await categories.create(store, "Аксессуары")
    await categories.create(store, "Премиум")

    await imports.import_bytes(
        store,
        "price.csv",
        (
            "Наименование,Артикул,Закупка,Цена продажи,Остаток,Категория\n"
            "Phone,B-2,1000,1500,5,смартфоны\n"
            "Case,C-3,100,200,3,Аксессуары\n"
        ).encode(),
    )
    first = await products.list(store, AssortmentFilters())
    phone = next(item for item in first.items if item.sku == "B-2")
    assert phone.id is not None
    assert phone.category == "Смартфоны"
    await products.update(
        store,
        phone.id,
        ProductPatch(provided=frozenset({"category"}), category="Премиум"),
    )

    summary = await imports.import_bytes(
        store,
        "price.csv",
        (
            "Наименование,Артикул,Закупка,Цена продажи,Остаток,Категория\n"
            "Phone new,B-2,1200,1800,7,Другое\n"
            "Tablet,D-4,2000,3000,2,аксессуары\n"
        ).encode(),
        ImportOptions(replace=True),
    )
    page = await products.list(store, AssortmentFilters())
    by_sku = {item.sku: item for item in page.items}

    assert (summary.created, summary.updated, summary.skipped, summary.removed) == (1, 1, 0, 1)
    assert by_sku["B-2"].name == "Phone new"
    assert by_sku["B-2"].category == "Премиум"
    assert (by_sku["B-2"].purchase_price, by_sku["B-2"].retail_price) == (
        Decimal("1200.00"),
        Decimal("1800.00"),
    )
    assert "C-3" not in by_sku
    assert by_sku["D-4"].category == "Аксессуары"
    assert bought_product in {item.product_id for item in page.items}
    kept_categories = {item.name: item.products for item in await categories.list(store)}
    assert kept_categories == {"Аксессуары": 1, "Премиум": 1, "Смартфоны": 0}
    assert listener.seen


async def test_a_replace_import_with_no_applicable_rows_keeps_the_assortment(
    db: DatabaseAccess,
) -> None:
    store, _, _ = await seed(db)
    imports, products = services(db)
    await imports.import_bytes(
        store, "price.csv", "Наименование,Артикул,Цена\nCase,B-2,200\n".encode()
    )

    summary = await imports.import_bytes(
        store,
        "price.csv",
        "Наименование,Артикул,Цена\nBought,A-1,1000\n".encode(),
        ImportOptions(replace=True),
    )
    page = await products.list(store, AssortmentFilters())

    assert (summary.created, summary.updated, summary.skipped, summary.removed) == (0, 0, 1, 0)
    assert any(item.sku == "B-2" for item in page.items)


async def test_a_replace_import_announces_a_changed_retail_price(db: DatabaseAccess) -> None:
    store, _, _ = await seed(db)
    listener = Listener()
    imports, _ = imports_with(db, listener)
    await imports.import_bytes(
        store,
        "price.csv",
        "Наименование,Артикул,Закупка,Цена продажи\nCase,B-2,1000,1500\n".encode(),
    )

    await imports.import_bytes(
        store,
        "price.csv",
        "Наименование,Артикул,Закупка,Цена продажи\nCase,B-2,1000,1800\n".encode(),
        ImportOptions(replace=True),
    )

    assert [(org, changes) for org, changes in listener.seen] == [
        (
            store,
            (
                ProductPriceChange(
                    "B-2",
                    Decimal("1000.00"),
                    Decimal("1800.00"),
                ),
            ),
        )
    ]
