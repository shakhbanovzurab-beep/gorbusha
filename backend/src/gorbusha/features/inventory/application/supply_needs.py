"""Reading what the store has to buy for the orders its buyers have placed."""

from collections.abc import Mapping, Sequence
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.position_edit import broadcast_positions
from gorbusha.features.inventory.application.supply_read import SupplyRead
from gorbusha.features.inventory.domain.needs import Demand, Need, shared_out
from gorbusha.features.inventory.domain.positions import balance_of
from gorbusha.features.inventory.domain.products import AssortmentItem, normalize_sku
from gorbusha.features.inventory.domain.supply import NO_DECISION, SupplyFacts, ranked
from gorbusha.features.sales.contracts.inventory import STORE_SALES


class SupplyNeeds:
    """The goods sold on demand that nobody has bought yet."""

    def __init__(self, transactions: Transactions, ports: PortDirectory) -> None:
        self._transactions = transactions
        self._ports = ports

    async def read(self, org_id: UUID) -> tuple[Need, ...]:
        """Every need of the store, by name; none while the broadcast is off."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            positions = await broadcast_positions(session, self._ports, org_id)
            if positions is None:
                return ()
            return await self._needs(session, org_id, positions.items, positions.supply)

    async def _needs(
        self,
        session: AsyncSession,
        org_id: UUID,
        items: Sequence[AssortmentItem],
        supply: SupplyRead,
    ) -> tuple[Need, ...]:
        sales = self._ports.get(STORE_SALES)
        lines = await sales.pending_lines(session, org_id)
        pending = {line.sku: line.quantity for line in lines}
        names = {line.sku: line.name for line in lines}
        drafted = _drafted(supply)
        found: list[Need] = []
        shown: set[str] = set()
        for item in items:
            if item.supply is None:
                continue
            shown.add(item.supply.sku)
            demand = _demand(item.supply, pending, drafted)
            # Свой товар, который поставщики не продают, магазин закупает как закупал.
            if demand.uncovered and (item.supply.broadcast or _on_demand(item, pending, supply)):
                found.append(_need(item.supply.sku, item.name, item.country, demand, supply))
        gone = _gone(shown, pending, supply)
        sold = await sales.names(session, org_id, tuple(normalize_sku(key) for key in gone))
        names |= {line.sku: line.name for line in sold}
        for key in gone:
            demand = Demand(
                pending=pending.get(normalize_sku(key), 0),
                balance=balance_of(key, (), supply.view),
                incoming=supply.view.incoming.get(key, 0),
                drafted=drafted.get(key, 0),
            )
            if demand.uncovered:
                name = names.get(normalize_sku(key), key)
                found.append(_need(key, name, "", demand, supply))
        return tuple(sorted(found, key=lambda need: (need.name.casefold(), need.sku)))


def _need(key: str, name: str, country: str, demand: Demand, supply: SupplyRead) -> Need:
    view = supply.view
    listings = ranked(
        view.listings.get(key, ()), view.settings, view.decisions.get(key, NO_DECISION)
    )
    lines, missing = shared_out(demand.uncovered, listings)
    return Need(key, name, country, demand.uncovered, lines, missing)


def _demand(facts: SupplyFacts, pending: Mapping[str, int], drafted: Mapping[str, int]) -> Demand:
    return Demand(
        pending=sum(pending.get(normalize_sku(sku), 0) for sku in facts.skus),
        balance=facts.balance,
        incoming=facts.incoming,
        drafted=drafted.get(facts.sku, 0),
    )


def _on_demand(item: AssortmentItem, pending: Mapping[str, int], supply: SupplyRead) -> bool:
    """Whether buyers ordered the good while it stood under the broadcast's own SKU."""
    if item.supply is None:
        return False
    key = normalize_sku(item.supply.sku)
    return key in pending or key in supply.view.sold


def _gone(shown: set[str], pending: Mapping[str, int], supply: SupplyRead) -> tuple[str, ...]:
    """The goods buyers ordered on demand that no longer stand in the showcase."""
    known = supply.view.listings.keys() | supply.view.decisions.keys() | set(supply.links.values())
    asked = pending.keys() | supply.view.sold.keys()
    by_sku = {normalize_sku(key): key for key in known} | {
        sku: sku.upper() for sku in asked if sku.startswith("gb-")
    }
    return tuple(sorted(by_sku[sku] for sku in asked & by_sku.keys() if by_sku[sku] not in shown))


def _drafted(supply: SupplyRead) -> dict[str, int]:
    found: dict[str, int] = {}
    for line in supply.purchases:
        key = supply.key_of(line.product_id)
        if key is not None and line.drafted:
            found[key] = found.get(key, 0) + line.drafted
    return found
