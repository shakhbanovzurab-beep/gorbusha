"""The store's inventory totals for the dashboard (G11.1)."""

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class InventoryTotals:
    """How many positions the store keeps and how many units are on the shelf."""

    products: int
    in_stock: int
    units: int


class InventoryAnalytics(Protocol):
    """Reads one store's current inventory for the dashboard."""

    async def totals(self, home: Home, org_id: UUID) -> InventoryTotals:
        """The number of positions and the units on hand."""
        ...


INVENTORY_ANALYTICS: PortKey[InventoryAnalytics] = PortKey("inventory.analytics")
