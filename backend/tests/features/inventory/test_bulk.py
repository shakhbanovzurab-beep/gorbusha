"""Bulk price, stock and category edits over the store assortment (2026-12-08)."""

from decimal import Decimal

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.features.inventory.application.assortment import AssortmentFilters
from gorbusha.features.inventory.application.bulk_products import BulkEdit, BulkTarget
from gorbusha.features.inventory.application.products import PurchaseSettings
from gorbusha.features.inventory.domain.products import ManualDraft, ProductPatch
from tests.features.inventory.test_products import products, seed
from tests.harness.database_access import DatabaseAccess


async def test_a_bulk_edit_covers_a_bought_product_and_a_manual_one(
    homes: DatabaseAccess,
) -> None:
    store, _, product = await seed(homes)
    service = products(homes)
    manual = await service.create_manual(
        Home.RU,
        store,
        ManualDraft(
            sku="M-1",
            name="Manual",
            purchase_price=Decimal("800"),
            stock=2,
        ),
    )

    updated = await service.bulk_update(
        Home.RU,
        store,
        (BulkTarget(product_id=product), BulkTarget(id=manual.id)),
        BulkEdit(stock_delta=5, category="Аксессуары", markup_percent=Decimal("25")),
    )
    page = await service.list(Home.RU, store, AssortmentFilters())
    bought = next(item for item in page.items if item.product_id == product)
    handmade = next(item for item in page.items if item.sku == "M-1")

    assert updated == 2
    assert (bought.retail_price, bought.stock, bought.category) == (
        Decimal("1250"),
        6,
        "Аксессуары",
    )
    assert (handmade.retail_price, handmade.stock, handmade.category) == (
        Decimal("1000"),
        7,
        "Аксессуары",
    )


async def test_an_explicit_bulk_price_beats_the_markup_and_can_be_cleared(
    homes: DatabaseAccess,
) -> None:
    store, _, product = await seed(homes)
    service = products(homes)

    await service.bulk_update(
        Home.RU,
        store,
        (BulkTarget(product_id=product),),
        BulkEdit(retail_price_set=True, retail_price=Decimal("1400")),
    )
    page = await service.list(Home.RU, store, AssortmentFilters())
    assert page.items[0].retail_price == Decimal("1400")

    await service.bulk_update(
        Home.RU,
        store,
        (BulkTarget(product_id=product),),
        BulkEdit(retail_price_set=True, retail_price=None),
    )
    page = await service.list(Home.RU, store, AssortmentFilters())
    assert page.items[0].retail_price is None


async def test_a_bulk_delete_removes_manual_items_and_bought_settings(
    homes: DatabaseAccess,
) -> None:
    store, _, product = await seed(homes)
    service = products(homes)
    manual = await service.create_manual(
        Home.RU, store, ManualDraft(sku="M-1", name="Manual", stock=3)
    )
    await service.bulk_update(
        Home.RU,
        store,
        (BulkTarget(product_id=product),),
        BulkEdit(category="Смартфоны"),
    )

    removed = await service.bulk_delete(
        Home.RU,
        store,
        (BulkTarget(product_id=product), BulkTarget(id=manual.id)),
    )
    page = await service.list(Home.RU, store, AssortmentFilters())

    assert removed == 2
    assert [item.product_id for item in page.items] == [product]
    assert page.items[0].id is None
    assert page.items[0].category == ""


async def test_a_bulk_stock_sets_the_same_positive_remainder_for_both_kinds(
    homes: DatabaseAccess,
) -> None:
    store, _, product = await seed(homes)
    service = products(homes)
    manual = await service.create_manual(
        Home.RU, store, ManualDraft(sku="M-1", name="Manual", stock=1)
    )

    await service.bulk_update(
        Home.RU,
        store,
        (BulkTarget(id=manual.id), BulkTarget(product_id=product)),
        BulkEdit(stock=4),
    )
    page = await service.list(Home.RU, store, AssortmentFilters())
    bought = next(item for item in page.items if item.product_id == product)
    handmade = next(item for item in page.items if item.sku == "M-1")

    assert (handmade.stock, bought.stock) == (4, 4)


async def test_stock_never_becomes_negative_and_a_manual_edit_is_refused(
    homes: DatabaseAccess,
) -> None:
    store, _, product = await seed(homes)
    service = products(homes)
    manual = await service.create_manual(
        Home.RU, store, ManualDraft(sku="M-1", name="Manual", stock=0)
    )

    await service.bulk_update(
        Home.RU,
        store,
        (BulkTarget(id=manual.id),),
        BulkEdit(stock_delta=-5),
    )
    await service.set_purchase_settings(
        Home.RU,
        store,
        product,
        PurchaseSettings(retail_price=None, stock_adjustment=-10),
    )
    page = await service.list(Home.RU, store, AssortmentFilters())
    handmade = next(item for item in page.items if item.sku == "M-1")
    bought = next(item for item in page.items if item.product_id == product)

    with pytest.raises(AppError) as refused:
        await service.update(
            Home.RU,
            store,
            manual.id,
            ProductPatch(provided=frozenset({"stock_adjustment"}), stock_adjustment=-1),
        )

    assert (handmade.stock, bought.stock) == (0, 0)
    assert refused.value.code == "store_product_stock_negative"
