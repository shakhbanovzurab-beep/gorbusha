"""The store's inventory totals over its live assortment (G11.1)."""

from uuid import UUID

from gorbusha.features.inventory.application.products import StoreProducts
from gorbusha.features.inventory.contracts.analytics import InventoryAnalytics, InventoryTotals
from gorbusha.features.inventory.domain.products import own_units


class InventoryAnalyticsReader(InventoryAnalytics):
    """Counts the store's own positions and units, not the whole market."""

    def __init__(self, products: StoreProducts) -> None:
        self._products = products

    async def totals(self, org_id: UUID) -> InventoryTotals:
        # Товары поставщиков в витрине магазину ещё не принадлежат.
        items = [
            item
            for item in await self._products.assortment(org_id)
            if item.id is not None or item.product_id is not None
        ]
        return InventoryTotals(
            products=len(items),
            in_stock=sum(1 for item in items if own_units(item) > 0),
            units=sum(own_units(item) for item in items),
        )
