"""A store price-list import recalculates retail from the purchase price and markup."""

from decimal import Decimal

from gorbusha.features.inventory.application.assortment import AssortmentFilters
from gorbusha.features.inventory.application.markup import StoreMarkups
from tests.features.inventory.products_world import store_ports
from tests.features.inventory.test_imports import services
from tests.features.inventory.test_products import seed
from tests.harness.database_access import DatabaseAccess


async def test_an_import_that_changes_purchase_price_recalculates_retail_with_markup(
    db: DatabaseAccess,
) -> None:
    store, _, _ = await seed(db)
    imports, products = services(db)
    await StoreMarkups(db.transactions, store_ports()).set(store, "percent", Decimal("3"))
    await imports.import_bytes(
        store,
        "price.csv",
        "Наименование,Артикул,Цена\nCase,B-2,50000\n".encode(),
    )

    await imports.import_bytes(
        store,
        "price.csv",
        "Наименование,Артикул,Цена\nCase,B-2,55900\n".encode(),
    )
    page = await products.list(store, AssortmentFilters())
    found = next(item for item in page.items if item.sku == "B-2")

    assert (found.purchase_price, found.retail_price) == (Decimal("55900.00"), Decimal("57600"))
