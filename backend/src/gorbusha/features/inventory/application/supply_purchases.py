"""What the store's own orders change for its showcase positions."""

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.trade_lock import lock_account_trade
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.contracts.supply import MARKET_SUPPLY
from gorbusha.features.inventory.application.position_edit import broadcast_positions
from gorbusha.features.inventory.application.supply_rows import decision_rows, write_links
from gorbusha.features.inventory.domain.positions import balance_of
from gorbusha.features.orders.contracts.inventory import (
    STORE_PURCHASES,
    OrderedLine,
    PurchaseRemovals,
)


async def link_order(
    session: AsyncSession, ports: PortDirectory, org_id: UUID, order_id: UUID, now: datetime
) -> None:
    """Remember which good every ordered product is while its supplier still lists it.

    A listing may change its country or leave the market before the delivery; the units on
    their way must still meet the buyers who wait for them.
    """
    lines = await ports.get(STORE_PURCHASES).order_lines(session, org_id, order_id)
    listings = await ports.get(MARKET_SUPPLY).listings_of(
        session, {line.supplier_product_id for line in lines}
    )
    found = {
        line.product_id: listing.identity.key
        for line in lines
        if (listing := listings.get(line.product_id)) is not None
    }
    await write_links(session, org_id, found, now)


class SupplyRemovals(PurchaseRemovals):
    """An order the store removed from its list must not turn sold units into a debt.

    Its units leave the store's stock, as before; the part of them already sold was bought,
    so the position's account closes that part.
    """

    def __init__(self, ports: PortDirectory) -> None:
        self._ports = ports

    async def order_removed(
        self, session: AsyncSession, store_org_id: UUID, lines: tuple[OrderedLine, ...]
    ) -> None:
        """Close what the removed units had covered; without the broadcast there is no debt."""
        await lock_account_trade(session, store_org_id)
        positions = await broadcast_positions(session, self._ports, store_org_id)
        if positions is None:
            return
        view = positions.supply.view
        owed = {
            item.supply.sku: -item.supply.balance - item.supply.incoming
            for item in positions.items
            if item.supply is not None
        }
        removed: dict[str, int] = {}
        for line in lines:
            key = positions.supply.key_of(line.product_id)
            if key is not None:
                removed[key] = removed.get(key, 0) + line.quantity
        decisions = await decision_rows(session, store_org_id, tuple(removed), datetime.now(UTC))
        for key, quantity in removed.items():
            alone = -balance_of(key, (), view) - view.incoming.get(key, 0)
            closed = min(quantity, max(0, owed.get(key, alone)))
            if closed:
                decisions.edit(key).settled += closed
