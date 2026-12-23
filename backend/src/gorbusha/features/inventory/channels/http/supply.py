"""The suppliers' goods in the store's showcase: `/v1/store/supply` (ADR 0125).

The tool itself is switched with the account's other tools; here the store sets what it takes.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.supply_desk import SupplyDesk
from gorbusha.features.inventory.application.supply_needs import SupplyNeeds
from gorbusha.features.inventory.channels.http.access import StoreAccess, require_store
from gorbusha.features.inventory.channels.http.supply_schemas import (
    SupplyDecisionIn,
    SupplyDecisionOut,
    SupplyGoodList,
    SupplyGoodsQueryIn,
    SupplyNeedList,
    SupplyOverviewOut,
    SupplyPatchIn,
    goods_out,
    needs_out,
    overview_out,
)


def build_supply_router(
    desk: SupplyDesk, needs: SupplyNeeds, transactions: Transactions, ports: PortDirectory
) -> APIRouter:
    """Read and set the broadcast, decide about its goods and read what to buy."""
    router = APIRouter(prefix="/v1/store/supply", tags=["inventory"])
    dependency = require_store(transactions, ports)

    @router.get("")
    async def read_supply(
        access: Annotated[StoreAccess, Depends(dependency)],
    ) -> SupplyOverviewOut:
        """The broadcast's scope, its suppliers and how many goods it shows."""
        return overview_out(await desk.overview(access.account_id))

    @router.patch("")
    async def change_supply(
        body: SupplyPatchIn, access: Annotated[StoreAccess, Depends(dependency)]
    ) -> SupplyOverviewOut:
        """Set which goods and whose goods the showcase takes; 409 while the tool is off."""
        return overview_out(await desk.change(access.account_id, body.change()))

    @router.get("/goods")
    async def list_supply_goods(
        query: Annotated[SupplyGoodsQueryIn, Query()],
        access: Annotated[StoreAccess, Depends(dependency)],
    ) -> SupplyGoodList:
        """The market's goods, identical ones as one, with every supplier's offer."""
        page = await desk.goods(access.account_id, query.filters(), query.cursor, query.limit)
        return goods_out(page)

    @router.post("/goods/decisions")
    async def decide_supply_goods(
        body: SupplyDecisionIn, access: Annotated[StoreAccess, Depends(dependency)]
    ) -> SupplyDecisionOut:
        """Show or hide goods, choose their supplier or give them a price of their own."""
        updated = await desk.decide(access.account_id, body.wanted(), body.edit())
        return SupplyDecisionOut(updated=updated)

    @router.get("/needs")
    async def list_supply_needs(
        access: Annotated[StoreAccess, Depends(dependency)],
    ) -> SupplyNeedList:
        """What the buyers ordered and the store has not bought yet, by supplier."""
        return needs_out(await needs.read(access.account_id))

    return router
