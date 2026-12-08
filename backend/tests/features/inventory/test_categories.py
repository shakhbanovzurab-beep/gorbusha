"""The store's categories: stored, imported and used as a filter (2026-12-08)."""

from gorbusha.core.kernel.homes import Home
from gorbusha.features.inventory.application.assortment import AssortmentFilters
from gorbusha.features.inventory.application.categories import StoreCategories
from gorbusha.features.inventory.domain.products import ManualDraft
from tests.features.inventory.test_products import products, seed
from tests.harness.database_access import DatabaseAccess


async def test_categories_merge_stored_and_imported_names_and_filter_products(
    homes: DatabaseAccess,
) -> None:
    store, _, _ = await seed(homes)
    categories = StoreCategories(homes.transactions)
    service = products(homes)

    created = await categories.create(Home.RU, store, "  Смартфоны  ")
    again = await categories.create(Home.RU, store, "смартфоны")
    await categories.create(Home.RU, store, "Аксессуары")
    await service.create_manual(
        Home.RU,
        store,
        ManualDraft(sku="M-1", name="Phone", category="Смартфоны", stock=1),
    )
    await service.create_manual(
        Home.RU,
        store,
        ManualDraft(sku="M-2", name="Case", category="Импортированные", stock=1),
    )

    found = {item.name: item.products for item in await categories.list(Home.RU, store)}
    phones = await service.list(Home.RU, store, AssortmentFilters(category="Смартфоны", limit=200))
    empty = await service.list(Home.RU, store, AssortmentFilters(category="Аксессуары", limit=200))

    assert created.name == "Смартфоны"
    assert again.name == "Смартфоны"
    assert found == {"Аксессуары": 0, "Импортированные": 1, "Смартфоны": 1}
    assert [item.sku for item in phones.items] == ["M-1"]
    assert empty.items == ()
