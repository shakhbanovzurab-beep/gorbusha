"""The store's global markup: `GET/PUT /v1/store/markup` (G11.2)."""

from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.markup import MarkupFacts, StoreMarkups
from gorbusha.features.inventory.channels.http.access import StoreAccess, require_store


class StoreMarkupOut(BaseModel):
    """The store's markup over the purchase price."""

    kind: str
    value: Decimal


class StoreMarkupIn(BaseModel):
    """The markup to set; percent is a share of the purchase, fixed is roubles."""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["percent", "fixed"]
    value: Annotated[Decimal, Field(ge=0)]


def markup_out(facts: MarkupFacts) -> StoreMarkupOut:
    return StoreMarkupOut(kind=facts.kind, value=facts.value)


def build_markup_router(
    markups: StoreMarkups, transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    """Read and change the markup every bought good without a retail price follows."""
    router = APIRouter(prefix="/v1/store", tags=["inventory"])
    dependency = require_store(transactions, ports)

    @router.get("/markup")
    async def read_markup(
        access: Annotated[StoreAccess, Depends(dependency)],
    ) -> StoreMarkupOut:
        """The store's markup; a store that never set one gets percent 0."""
        return markup_out(await markups.get(access.home, access.account_id))

    @router.put("/markup")
    async def change_markup(
        body: StoreMarkupIn, access: Annotated[StoreAccess, Depends(dependency)]
    ) -> StoreMarkupOut:
        """Set the markup; the Telegram showcase and the cabinet read the same value."""
        return markup_out(await markups.set(access.home, access.account_id, body.kind, body.value))

    return router
