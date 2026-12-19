"""The store's categories: stored, imported and used as a filter (2026-12-08)."""

from decimal import Decimal
from uuid import UUID

import pytest
import sqlalchemy as sa

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.inventory.application.assortment import AssortmentFilters
from gorbusha.features.inventory.application.bulk_products import BulkEdit
from gorbusha.features.inventory.application.products import PurchaseSettings
from gorbusha.features.inventory.domain.products import ManualDraft
from gorbusha.features.orders.infrastructure.records import Order
from tests.features.inventory.test_products import category_service, products, seed
from tests.harness.database_access import DatabaseAccess


async def test_categories_merge_stored_and_imported_names_and_filter_products(
    db: DatabaseAccess,
) -> None:
    store, _, _ = await seed(db)
    categories = category_service(db)
    service = products(db)

    created = await categories.create(store, "  Смартфоны  ")
    again = await categories.create(store, "смартфоны")
    await categories.create(store, "Аксессуары")
    await service.create_manual(
        store,
        ManualDraft(sku="M-1", name="Phone", category="Смартфоны", stock=1),
    )
    await service.create_manual(
        store,
        ManualDraft(sku="M-2", name="Case", category="Импортированные", stock=1),
    )
    imported = await categories.create(store, "импортированные")

    found = {item.name: item.products for item in await categories.list(store)}
    phones = await service.list(store, AssortmentFilters(category="Смартфоны", limit=200))
    empty = await service.list(store, AssortmentFilters(category="Аксессуары", limit=200))

    assert created.name == "Смартфоны"
    assert again.name == "Смартфоны"
    assert imported.name == "Импортированные"
    assert found == {"Аксессуары": 0, "Импортированные": 1, "Смартфоны": 1}
    assert [item.sku for item in phones.items] == ["M-1"]
    assert empty.items == ()


async def test_renaming_a_category_moves_its_products_and_keeps_the_new_name(
    db: DatabaseAccess,
) -> None:
    store, _, _ = await seed(db)
    categories = category_service(db)
    service = products(db)
    await categories.create(store, "Смартфоны")
    await categories.create(store, "Аксессуары")
    await service.create_manual(
        store,
        ManualDraft(sku="M-1", name="Phone", category="Смартфоны", stock=1),
    )

    renamed = await categories.rename(store, "смартфоны", "  Телефоны  ")
    found = {item.name: item.products for item in await categories.list(store)}
    phones = await service.list(store, AssortmentFilters(category="Телефоны", limit=200))

    assert (renamed.name, renamed.products) == ("Телефоны", 1)
    assert found == {"Аксессуары": 0, "Телефоны": 1}
    assert [item.sku for item in phones.items] == ["M-1"]

    with pytest.raises(AppError) as conflict:
        await categories.rename(store, "Телефоны", "АКСЕССУАРЫ")
    with pytest.raises(AppError) as missing:
        await categories.rename(store, "Нет такой", "Другая")

    assert conflict.value.code == "store_category_exists"
    assert missing.value.code == "store_category_not_found"


async def test_deleting_a_category_returns_its_products_to_uncategorized(
    db: DatabaseAccess,
) -> None:
    store, _, _ = await seed(db)
    categories = category_service(db)
    service = products(db)
    await categories.create(store, "Смартфоны")
    await service.create_manual(
        store,
        ManualDraft(sku="M-1", name="Phone", category="Смартфоны", stock=1),
    )

    moved = await categories.delete(store, "смартфоны")
    page = await service.list(store, AssortmentFilters(limit=200))

    assert moved == 1
    assert await categories.list(store) == ()
    assert page.items[0].category == ""


async def test_bulk_edit_of_a_category_reuses_bulk_rules_and_can_uncategorize(
    db: DatabaseAccess,
) -> None:
    store, _, _ = await seed(db)
    service = products(db)
    first = await service.create_manual(
        store,
        ManualDraft(
            sku="M-1",
            name="Phone",
            category="Смартфоны",
            purchase_price=Decimal("1000"),
            stock=1,
        ),
    )
    second = await service.create_manual(
        store,
        ManualDraft(
            sku="M-2",
            name="Case",
            category="Смартфоны",
            purchase_price=Decimal("200"),
            stock=2,
        ),
    )
    other = await service.create_manual(
        store,
        ManualDraft(sku="M-3", name="Cable", category="Аксессуары", stock=3),
    )

    updated = await service.bulk_update_category(
        store,
        "смартфоны",
        BulkEdit(markup_percent=Decimal("20"), stock=5),
    )
    page = await service.list(store, AssortmentFilters(limit=200))
    by_sku = {item.sku: item for item in page.items}
    assert updated == 2
    assert (by_sku["M-1"].retail_price, by_sku["M-1"].stock) == (Decimal("1200"), 5)
    assert (by_sku["M-2"].retail_price, by_sku["M-2"].stock) == (Decimal("240"), 5)
    assert (by_sku["M-3"].retail_price, by_sku["M-3"].stock) == (None, 3)
    assert {by_sku[first.sku].category, by_sku[second.sku].category} == {"Смартфоны"}

    moved = await service.bulk_update_category(store, "Смартфоны", BulkEdit(category=""))
    page = await service.list(store, AssortmentFilters(limit=200))
    by_sku = {item.sku: item for item in page.items}

    assert moved == 2
    assert (by_sku["M-1"].category, by_sku["M-2"].category) == ("", "")
    assert by_sku[other.sku].category == "Аксессуары"


async def hide_delivered_order(db: DatabaseAccess, store: UUID) -> None:
    async with db.transactions.begin(TenancyScope(org_id=store)) as session:
        order = await session.scalar(sa.select(Order))
        assert order is not None
        order.store_deleted_at = sa.func.now()


async def test_category_counts_ignore_settings_of_products_outside_the_assortment(
    db: DatabaseAccess,
) -> None:
    store, _, product = await seed(db)
    service = products(db)
    categories = category_service(db)
    await categories.create(store, "Смартфоны")
    await service.set_purchase_settings(
        store,
        product,
        PurchaseSettings(retail_price=Decimal("1500"), stock_adjustment=0, category="Смартфоны"),
    )
    await service.create_manual(
        store, ManualDraft(sku="M-1", name="Case", category="Аксессуары", stock=1)
    )
    await hide_delivered_order(db, store)

    found = {item.name: item for item in await categories.list(store)}

    assert (found["Смартфоны"].products, found["Смартфоны"].total_products) == (0, 0)
    assert (found["Аксессуары"].products, found["Аксессуары"].total_products) == (1, 1)


async def test_a_category_of_an_invisible_product_is_not_materialized(
    db: DatabaseAccess,
) -> None:
    store, _, product = await seed(db)
    service = products(db)
    await service.set_purchase_settings(
        store,
        product,
        PurchaseSettings(retail_price=Decimal("1500"), stock_adjustment=0, category="Призрак"),
    )
    await hide_delivered_order(db, store)

    assert await category_service(db).list(store) == ()


async def test_category_bulk_edit_targets_only_the_visible_assortment(
    db: DatabaseAccess,
) -> None:
    store, _, product = await seed(db)
    service = products(db)
    categories = category_service(db)
    await categories.create(store, "Смартфоны")
    await service.set_purchase_settings(
        store,
        product,
        PurchaseSettings(retail_price=Decimal("1300"), stock_adjustment=0, category="Смартфоны"),
    )
    await service.create_manual(
        store,
        ManualDraft(
            sku="M-1",
            name="Phone",
            category="Смартфоны",
            purchase_price=Decimal("1000"),
            stock=1,
        ),
    )
    await hide_delivered_order(db, store)

    updated = await service.bulk_update_category(
        store, "Смартфоны", BulkEdit(markup_percent=Decimal("20"))
    )
    page = await service.list(store, AssortmentFilters(limit=200))
    manual = next(item for item in page.items if item.sku == "M-1")

    assert updated == 1
    assert manual.retail_price == Decimal("1200")
