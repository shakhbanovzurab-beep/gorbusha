"""The public storefront projection: platform categories, no supplier names."""

from decimal import Decimal

from gorbusha.features.inventory.application.categories import StoreCategories
from gorbusha.features.inventory.application.products import PurchaseSettings
from gorbusha.features.inventory.application.storefront import StoreAssortmentReader
from gorbusha.features.inventory.domain.products import ManualDraft
from tests.features.inventory.test_products import products, seed
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_the_storefront_uses_platform_categories_and_hides_supplier_names(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, _, product = await seed(db)
    service = products(db)
    categories = StoreCategories(db.transactions)
    reader = StoreAssortmentReader(service, categories)
    await service.set_purchase_settings(
        store,
        product,
        PurchaseSettings(retail_price=Decimal("1500"), stock_adjustment=0, category="Смартфоны"),
    )
    await service.create_manual(
        store,
        ManualDraft(
            sku="M-1",
            name="Case",
            category="Аксессуары",
            purchase_price=Decimal("200"),
            retail_price=Decimal("500"),
            stock=2,
        ),
    )
    await categories.create(store, "Пустая")

    found = await reader.categories(store)
    phones = await reader.storefront(store, category="смартфоны")
    cases = await reader.storefront(store, category="Аксессуары")
    by_supplier = await reader.storefront(store, query="Поставщик")
    by_name = await reader.storefront(store, query="phone")

    assert found == ("Аксессуары", "Пустая", "Смартфоны")
    assert [item.name for item in phones.items] == ["Phone"]
    assert phones.items[0].cost == Decimal("1000")
    assert not hasattr(phones.items[0], "supplier_name")
    assert [item.name for item in cases.items] == ["Case"]
    assert by_supplier.items == ()
    assert [item.name for item in by_name.items] == ["Phone"]


async def test_empty_categories_fall_back_to_sellable_product_categories(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, _, product = await seed(db)
    service = products(db)
    reader = StoreAssortmentReader(service)
    await service.set_purchase_settings(
        store,
        product,
        PurchaseSettings(retail_price=Decimal("1500"), stock_adjustment=0, category="Телефоны"),
    )

    assert await reader.categories(store) == ("Телефоны",)
