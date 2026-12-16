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
    all_products = await reader.all_products(store)

    assert tuple(item.name for item in found) == ("Аксессуары", "Пустая", "Смартфоны")
    assert [item.name for item in phones.items] == ["Phone"]
    assert phones.items[0].cost == Decimal("1000")
    assert not hasattr(phones.items[0], "supplier_name")
    assert [item.name for item in cases.items] == ["Case"]
    assert {item.name for item in all_products} == {"Phone", "Case"}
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

    fallback = await reader.categories(store)
    assert tuple(item.name for item in fallback) == ("Телефоны",)
    assert fallback[0].parent_id is None


async def test_the_storefront_sorts_by_price_with_cursor_pages(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, _, _ = await seed(db)
    service = products(db)
    categories = StoreCategories(db.transactions)
    reader = StoreAssortmentReader(service, categories)
    await categories.create(store, "Смартфоны")
    for sku, name, price in (
        ("M-3", "Gamma", "300"),
        ("M-1", "Alpha", "100"),
        ("M-2", "Beta", "200"),
    ):
        await service.create_manual(
            store,
            ManualDraft(
                sku=sku,
                name=name,
                category="Смартфоны",
                purchase_price=Decimal("50"),
                retail_price=Decimal(price),
                stock=2,
            ),
        )

    first = await reader.storefront(store, category="Смартфоны", sort="asc", limit=2)
    second = await reader.storefront(
        store, category="Смартфоны", sort="asc", limit=2, cursor=first.next_cursor
    )
    top = await reader.storefront(store, category="Смартфоны", sort="desc", limit=2)

    assert [item.name for item in first.items] == ["Alpha", "Beta"]
    assert first.next_cursor is not None
    assert [item.name for item in second.items] == ["Gamma"]
    assert second.next_cursor is None
    assert [item.name for item in top.items] == ["Gamma", "Beta"]
    assert top.next_cursor is not None


async def test_the_storefront_category_includes_its_subcategories(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, _, product = await seed(db)
    service = products(db)
    categories = StoreCategories(db.transactions)
    reader = StoreAssortmentReader(service, categories)
    parent = await categories.create(store, "Техника")
    child = await categories.create(store, "Смартфоны", parent.id)
    await service.set_purchase_settings(
        store,
        product,
        PurchaseSettings(retail_price=Decimal("1500"), stock_adjustment=0, category="Смартфоны"),
    )

    found = await reader.categories(store)
    by_id = {item.id: item for item in found}
    page = await reader.storefront(store, category="Техника")

    assert by_id[parent.id].parent_id is None
    assert by_id[child.id].parent_id == parent.id
    assert [item.name for item in page.items] == ["Phone"]
