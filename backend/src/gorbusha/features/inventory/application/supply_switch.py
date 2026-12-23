"""Switching the broadcast on and off together with the account's tool switches."""

from collections.abc import Mapping
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.trade_lock import lock_account_trade
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.assortment_read import read_store_goods
from gorbusha.features.inventory.application.price_changes import announce_prices
from gorbusha.features.inventory.application.supply_accounts import close_accounts, open_accounts
from gorbusha.features.inventory.application.supply_read import read_supply_settings, supply_of
from gorbusha.features.inventory.infrastructure.supply_records import StoreSupplySettings
from gorbusha.features.workspaces.contracts.tools import ON_DEMAND, AccountTools


class SupplySwitch(AccountTools):
    """Moves the store's stock between its own rows and the shared positions with the switch."""

    def __init__(self, ports: PortDirectory) -> None:
        self._ports = ports

    async def tools_changed(
        self, session: AsyncSession, org_id: UUID, modules: Mapping[str, bool]
    ) -> None:
        """Bring the broadcast to the state of its switch; the same state changes nothing."""
        wanted = modules.get(ON_DEMAND, False)
        await lock_account_trade(session, org_id)
        settings = await read_supply_settings(session, org_id)
        if settings.enabled == wanted:
            return
        now = datetime.now(UTC)
        own = await read_store_goods(session, self._ports, org_id)
        supply = await supply_of(
            session, self._ports, org_id, own.items, (settings, own.sold, own.markup)
        )
        if wanted:
            await open_accounts(session, org_id, own.items, supply, now)
        else:
            await close_accounts(session, org_id, own.items, supply, now)
        row = await session.get(StoreSupplySettings, org_id)
        if row is None:
            row = StoreSupplySettings(
                org_id=org_id, scope="all", suppliers_off=[], categories={}, enabled=wanted
            )
            session.add(row)
        row.enabled = wanted
        row.updated_at = now
        await announce_prices(session, self._ports, org_id)
