"""The store's markup over purchase prices (G11.2)."""

from decimal import Decimal

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.features.inventory.application.assortment import AssortmentFilters
from gorbusha.features.inventory.application.markup import StoreMarkups
from gorbusha.features.inventory.application.products import PurchaseSettings
from gorbusha.features.inventory.application.storefront import StoreAssortmentReader
from gorbusha.features.inventory.domain.products import ManualDraft
from tests.features.inventory.test_products import products, seed
from tests.harness.database_access import DatabaseAccess


def markups(homes: DatabaseAccess) -> StoreMarkups:
    return StoreMarkups(homes.transactions)


async def test_the_store_markup_becomes_the_retail_price_until_an_explicit_one(
    homes: DatabaseAccess,
) -> None:
    store, _, product = await seed(homes)
    service = products(homes)

    await markups(homes).set(Home.RU, store, "percent", Decimal("25"))
    page = await service.list(Home.RU, store, AssortmentFilters())

    item = page.items[0]
    assert item.retail_price == Decimal("1250")
    storefront = await StoreAssortmentReader(service).storefront(Home.RU, store)
    assert storefront.items[0].price == Decimal("1250")

    await service.set_purchase_settings(
        Home.RU,
        store,
        product,
        PurchaseSettings(retail_price=Decimal("1300"), stock_adjustment=0),
    )
    page = await service.list(Home.RU, store, AssortmentFilters())
    assert page.items[0].retail_price == Decimal("1300")


async def test_a_manual_item_without_a_retail_price_follows_the_markup(
    homes: DatabaseAccess,
) -> None:
    store, _, _ = await seed(homes)
    service = products(homes)
    await service.create_manual(
        Home.RU,
        store,
        ManualDraft(sku="M-1", name="Manual", purchase_price=Decimal("800"), stock=2),
    )
    await markups(homes).set(Home.RU, store, "percent", Decimal("25"))

    page = await service.list(Home.RU, store, AssortmentFilters())
    handmade = next(item for item in page.items if item.sku == "M-1")
    assert handmade.retail_price == Decimal("1000")


async def test_a_fixed_markup_adds_roubles_and_an_invalid_kind_is_refused(
    homes: DatabaseAccess,
) -> None:
    store, _, _ = await seed(homes)
    service = products(homes)

    await markups(homes).set(Home.RU, store, "fixed", Decimal("150"))
    page = await service.list(Home.RU, store, AssortmentFilters())
    assert page.items[0].retail_price == Decimal("1150")

    with pytest.raises(AppError) as refused:
        await markups(homes).set(Home.RU, store, "unknown", Decimal("10"))
    assert refused.value.code == "store_markup_kind_invalid"
