"""Nested store categories: subtree counts, filtering, nesting, renaming and deletion."""

import uuid
from decimal import Decimal
from uuid import UUID

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.inventory.application.assortment import AssortmentFilters
from gorbusha.features.inventory.application.bulk_products import BulkEdit
from gorbusha.features.inventory.application.categories import StoreCategories
from gorbusha.features.inventory.application.products import StoreProducts
from gorbusha.features.inventory.domain.products import ManualDraft
from tests.features.inventory.test_products import products, seed
from tests.harness.database_access import DatabaseAccess


async def draft(service: StoreProducts, store: UUID, sku: str, category: str) -> None:
    await service.create_manual(
        store,
        ManualDraft(
            sku=sku,
            name=sku,
            category=category,
            purchase_price=Decimal("100"),
            stock=1,
        ),
    )


async def test_products_filter_and_counts_include_subcategories(db: DatabaseAccess) -> None:
    store, _, _ = await seed(db)
    categories, service = StoreCategories(db.transactions), products(db)
    phones = await categories.create(store, "Смартфоны")
    apple = await categories.create(store, "Apple", phones.id)
    await categories.create(store, "iPhone", apple.id)
    await categories.create(store, "Аксессуары")
    await draft(service, store, "M-1", "iPhone")
    await draft(service, store, "M-2", "Apple")
    await draft(service, store, "M-3", "Смартфоны")
    await draft(service, store, "M-4", "Аксессуары")

    found = {item.name: item for item in await categories.list(store)}
    root_page = await service.list(store, AssortmentFilters(category="Смартфоны", limit=200))
    apple_page = await service.list(store, AssortmentFilters(category="Apple", limit=200))
    leaf_page = await service.list(store, AssortmentFilters(category="iphone", limit=200))

    assert (found["Смартфоны"].parent_id, found["Смартфоны"].products) == (None, 1)
    assert found["Смартфоны"].total_products == 3
    assert (found["Apple"].parent_id, found["Apple"].products) == (phones.id, 1)
    assert found["Apple"].total_products == 2
    assert (found["iPhone"].parent_id, found["iPhone"].total_products) == (apple.id, 1)
    assert [item.sku for item in root_page.items] == ["M-1", "M-2", "M-3"]
    assert [item.sku for item in apple_page.items] == ["M-1", "M-2"]
    assert [item.sku for item in leaf_page.items] == ["M-1"]


async def test_moving_a_category_refuses_cycles_and_returns_to_the_top(db: DatabaseAccess) -> None:
    store, _, _ = await seed(db)
    categories = StoreCategories(db.transactions)
    first = await categories.create(store, "Техника")
    second = await categories.create(store, "Смартфоны", first.id)
    third = await categories.create(store, "iPhone", second.id)

    with pytest.raises(AppError) as loop:
        await categories.move(store, "Техника", third.id)
    with pytest.raises(AppError) as itself:
        await categories.move(store, "Техника", first.id)
    with pytest.raises(AppError) as missing:
        await categories.move(store, "Смартфоны", uuid.uuid4())

    moved = await categories.move(store, "Смартфоны", None)

    assert (loop.value.code, itself.value.code, missing.value.code) == (
        "store_category_move_into_itself",
        "store_category_move_into_itself",
        "store_category_parent_not_found",
    )
    assert (moved.parent_id, moved.total_products) == (None, 0)
    found = {item.name: item for item in await categories.list(store)}
    assert found["Техника"].total_products == 0
    assert found["iPhone"].parent_id == second.id


async def test_rename_keeps_children_and_delete_removes_the_subtree(db: DatabaseAccess) -> None:
    store, _, _ = await seed(db)
    categories, service = StoreCategories(db.transactions), products(db)
    phones = await categories.create(store, "Смартфоны")
    apple = await categories.create(store, "Apple", phones.id)
    await categories.create(store, "iPhone", apple.id)
    await categories.create(store, "Аксессуары")
    await draft(service, store, "M-1", "Apple")
    await draft(service, store, "M-2", "iPhone")
    await draft(service, store, "M-3", "Смартфоны")
    await draft(service, store, "M-4", "Аксессуары")

    renamed = await categories.rename(store, "Apple", "Техника Apple")
    after_rename = {item.name: item for item in await categories.list(store)}
    page = await service.list(store, AssortmentFilters(limit=200))
    by_sku = {item.sku: item for item in page.items}

    assert (renamed.name, renamed.parent_id, renamed.products, renamed.total_products) == (
        "Техника Apple",
        phones.id,
        1,
        2,
    )
    assert after_rename["iPhone"].parent_id == apple.id
    assert (by_sku["M-1"].category, by_sku["M-2"].category) == ("Техника Apple", "iPhone")

    moved = await categories.delete(store, "смартфоны")
    axes = {item.name for item in await categories.list(store)}
    page = await service.list(store, AssortmentFilters(limit=200))
    by_sku = {item.sku: item for item in page.items}

    assert moved == 3
    assert axes == {"Аксессуары"}
    assert (by_sku["M-1"].category, by_sku["M-2"].category, by_sku["M-3"].category) == ("", "", "")
    assert by_sku["M-4"].category == "Аксессуары"


async def test_bulk_category_edits_apply_to_the_whole_subtree(db: DatabaseAccess) -> None:
    store, _, _ = await seed(db)
    categories, service = StoreCategories(db.transactions), products(db)
    phones = await categories.create(store, "Смартфоны")
    await categories.create(store, "Apple", phones.id)
    await service.create_manual(
        store,
        ManualDraft(
            sku="M-1", name="M-1", category="Apple", purchase_price=Decimal("1000"), stock=1
        ),
    )
    await service.create_manual(
        store,
        ManualDraft(
            sku="M-2", name="M-2", category="Смартфоны", purchase_price=Decimal("500"), stock=1
        ),
    )
    await service.create_manual(
        store,
        ManualDraft(
            sku="M-3", name="M-3", category="Другое", purchase_price=Decimal("200"), stock=1
        ),
    )

    updated = await service.bulk_update_category(
        store, "смартфоны", BulkEdit(markup_percent=Decimal("20"), stock=5)
    )
    page = await service.list(store, AssortmentFilters(limit=200))
    by_sku = {item.sku: item for item in page.items}

    assert updated == 2
    assert (by_sku["M-1"].retail_price, by_sku["M-1"].stock) == (Decimal("1200"), 5)
    assert (by_sku["M-2"].retail_price, by_sku["M-2"].stock) == (Decimal("600"), 5)
    assert (by_sku["M-3"].retail_price, by_sku["M-3"].stock) == (None, 1)
