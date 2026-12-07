"""The store's inventory totals over its live assortment (G11.1)."""

from uuid import UUID

from gorbusha.core.kernel.homes import Home
from gorbusha.features.inventory.application.products import StoreProducts
from gorbusha.features.inventory.contracts.analytics import InventoryAnalytics, InventoryTotals


class InventoryAnalyticsReader(InventoryAnalytics):
    """Counts the store's own positions and units, not the whole market."""

    def __init__(self, products: StoreProducts) -> None:
        self._products = products

    async def totals(self, home: Home, org_id: UUID) -> InventoryTotals:
        items = await self._products.assortment(home, org_id)
        return InventoryTotals(
            products=len(items),
            in_stock=sum(1 for item in items if item.stock > 0),
            units=sum(max(0, item.stock) for item in items),
        )
