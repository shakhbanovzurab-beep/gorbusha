"""The store's markup over purchase prices (G11.2)."""

from decimal import Decimal
from uuid import UUID

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.assortment import AssortmentFilters
from gorbusha.features.inventory.application.bulk_products import BulkEdit, BulkTarget
from gorbusha.features.inventory.application.markup import StoreMarkups
from gorbusha.features.inventory.application.products import PurchaseSettings, StoreProducts
from gorbusha.features.inventory.application.storefront import StoreAssortmentReader
from gorbusha.features.inventory.contracts.prices import STORE_PRICE_LISTENER, ProductPriceChange
from gorbusha.features.inventory.domain.products import ManualDraft, ProductPatch
from gorbusha.features.orders.contracts.inventory import STORE_PURCHASES
from gorbusha.features.orders.infrastructure.inventory_reader import STORE_PURCHASES_READER
from gorbusha.features.sales.contracts.inventory import STORE_SALES
from gorbusha.features.sales.infrastructure.inventory_reader import STORE_SALES_READER
from tests.features.inventory.test_products import products, seed
from tests.harness.database_access import DatabaseAccess


def markups(db: DatabaseAccess) -> StoreMarkups:
    return StoreMarkups(db.transactions)


async def test_the_store_markup_becomes_the_retail_price_until_an_explicit_one(
    db: DatabaseAccess,
) -> None:
    store, _, product = await seed(db)
    service = products(db)

    await markups(db).set(store, "percent", Decimal("25"))
    page = await service.list(store, AssortmentFilters())

    item = page.items[0]
    assert item.retail_price == Decimal("1250")
    storefront = await StoreAssortmentReader(service).storefront(store)
    assert storefront.items[0].price == Decimal("1250")

    await service.set_purchase_settings(
        store,
        product,
        PurchaseSettings(retail_price=Decimal("1300"), stock_adjustment=0),
    )
    page = await service.list(store, AssortmentFilters())
    assert page.items[0].retail_price == Decimal("1300")


async def test_a_manual_item_without_a_retail_price_follows_the_markup(db: DatabaseAccess) -> None:
    store, _, _ = await seed(db)
    service = products(db)
    await service.create_manual(
        store,
        ManualDraft(sku="M-1", name="Manual", purchase_price=Decimal("800"), stock=2),
    )
    await markups(db).set(store, "percent", Decimal("25"))

    page = await service.list(store, AssortmentFilters())
    handmade = next(item for item in page.items if item.sku == "M-1")
    assert handmade.retail_price == Decimal("1000")


async def test_an_individual_bulk_markup_beats_the_global_one_without_doubling(
    db: DatabaseAccess,
) -> None:
    store, _, product = await seed(db)
    service = products(db)
    manual = await service.create_manual(
        store,
        ManualDraft(sku="M-1", name="Manual", purchase_price=Decimal("800"), stock=2),
    )
    await markups(db).set(store, "percent", Decimal("20"))

    page = await service.list(store, AssortmentFilters())
    bought = next(item for item in page.items if item.product_id == product)
    handmade = next(item for item in page.items if item.sku == "M-1")
    assert (bought.retail_price, handmade.retail_price) == (Decimal("1200"), Decimal("1000"))

    await service.bulk_update(
        store,
        (BulkTarget(product_id=product), BulkTarget(id=manual.id)),
        BulkEdit(markup_percent=Decimal("10")),
    )
    page = await service.list(store, AssortmentFilters())
    bought = next(item for item in page.items if item.product_id == product)
    handmade = next(item for item in page.items if item.sku == "M-1")
    assert (bought.retail_price, handmade.retail_price) == (Decimal("1100"), Decimal("900"))

    await markups(db).set(store, "percent", Decimal("30"))
    page = await service.list(store, AssortmentFilters())
    bought = next(item for item in page.items if item.product_id == product)
    handmade = next(item for item in page.items if item.sku == "M-1")
    assert (bought.retail_price, handmade.retail_price) == (Decimal("1100"), Decimal("900"))


async def test_clearing_an_individual_markup_returns_to_the_global_one(
    db: DatabaseAccess,
) -> None:
    store, _, product = await seed(db)
    service = products(db)
    await markups(db).set(store, "percent", Decimal("20"))
    await service.bulk_update(
        store,
        (BulkTarget(product_id=product),),
        BulkEdit(markup_percent=Decimal("10")),
    )
    await service.bulk_update(
        store,
        (BulkTarget(product_id=product),),
        BulkEdit(retail_price_set=True, retail_price=None),
    )

    page = await service.list(store, AssortmentFilters())

    assert page.items[0].retail_price == Decimal("1200")


async def test_a_percent_markup_rounds_up_to_fifty_roubles_for_global_and_individual(
    db: DatabaseAccess,
) -> None:
    store, _, _ = await seed(db)
    service = products(db)
    first = await service.create_manual(
        store,
        ManualDraft(sku="M-1", name="Phone", purchase_price=Decimal("55900"), stock=1),
    )
    await service.create_manual(
        store,
        ManualDraft(sku="M-2", name="Tablet", purchase_price=Decimal("55500"), stock=1),
    )

    await markups(db).set(store, "percent", Decimal("3"))
    page = await service.list(store, AssortmentFilters())
    by_sku = {item.sku: item for item in page.items}
    assert by_sku["M-1"].retail_price == Decimal("57600")
    assert by_sku["M-2"].retail_price == Decimal("57200")

    await markups(db).set(store, "percent", Decimal("0"))
    await service.bulk_update(
        store,
        (BulkTarget(id=first.id),),
        BulkEdit(markup_percent=Decimal("3")),
    )
    page = await service.list(store, AssortmentFilters())
    by_sku = {item.sku: item for item in page.items}
    assert (by_sku["M-1"].retail_price, by_sku["M-2"].retail_price) == (
        Decimal("57600"),
        Decimal("55500"),
    )


async def test_editing_purchase_price_recalculates_retail_with_the_percent_markup(
    db: DatabaseAccess,
) -> None:
    store, _, _ = await seed(db)
    seen: list[tuple[UUID, tuple[ProductPriceChange, ...]]] = []

    class Listener:
        async def product_prices_changed(
            self, org_id: UUID, changes: tuple[ProductPriceChange, ...]
        ) -> None:
            seen.append((org_id, changes))

    directory = PortDirectory()
    directory.install(
        [
            STORE_PURCHASES.bind(STORE_PURCHASES_READER),
            STORE_SALES.bind(STORE_SALES_READER),
            STORE_PRICE_LISTENER.bind(Listener()),
        ]
    )
    service = StoreProducts(db.transactions, directory)
    facts = await service.create_manual(
        store,
        ManualDraft(
            sku="M-1",
            name="Phone",
            purchase_price=Decimal("50000"),
            retail_price=Decimal("57000"),
            stock=1,
        ),
    )
    await markups(db).set(store, "percent", Decimal("3"))

    await service.update(
        store,
        facts.id,
        ProductPatch(
            provided=frozenset({"purchase_price", "retail_price"}),
            purchase_price=Decimal("55900"),
            retail_price=Decimal("57000"),
        ),
    )
    page = await service.list(store, AssortmentFilters())
    item = next(item for item in page.items if item.sku == "M-1")
    assert item.retail_price == Decimal("57600")
    assert seen == [(store, (ProductPriceChange("M-1", Decimal("55900"), Decimal("57600")),))]

    await service.update(
        store,
        facts.id,
        ProductPatch(
            provided=frozenset({"purchase_price"}),
            purchase_price=Decimal("55500"),
        ),
    )
    page = await service.list(store, AssortmentFilters())
    item = next(item for item in page.items if item.sku == "M-1")
    assert item.retail_price == Decimal("57200")


async def test_a_fixed_markup_adds_roubles_and_an_invalid_kind_is_refused(
    db: DatabaseAccess,
) -> None:
    store, _, _ = await seed(db)
    service = products(db)

    await markups(db).set(store, "fixed", Decimal("150"))
    page = await service.list(store, AssortmentFilters())
    assert page.items[0].retail_price == Decimal("1150")

    with pytest.raises(AppError) as refused:
        await markups(db).set(store, "unknown", Decimal("10"))
    assert refused.value.code == "store_markup_kind_invalid"
