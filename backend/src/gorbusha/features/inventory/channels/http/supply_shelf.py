"""Where the suppliers' goods stand in the store's categories: `/v1/store/supply/categories`.

The goods are filed automatically into the categories the store already has (ADR 0128). Here
the store sees the ones without a place and corrects any of them.
"""

from typing import Annotated, Literal, Self
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.supply_shelf import (
    ShelfFilters,
    ShelfMove,
    ShelfPage,
    SupplyShelf,
)
from gorbusha.features.inventory.channels.http.access import StoreAccess, require_store
from gorbusha.features.inventory.channels.http.supply_schemas import SupplySku

Subject = Annotated[str, Field(pattern=r"^(model|line):", max_length=600)]


class SupplyShelfModelOut(BaseModel):
    """One model of the suppliers' goods and the categories its variants stand in."""

    subject: str
    name: str
    skus: list[str]
    categories: list[str] = Field(description="Empty names mean goods without a category.")
    origin: Literal["tree", "model", "rule", "store"]
    doubt: Literal["nothing", "several"] | None
    line: str | None = Field(description="The rule for every good of the same type and brand.")
    line_goods: int
    rule: str | None = Field(description="The store's rule in effect; drop it to file by the tree.")
    unplaced: bool


class SupplyLeftoverOut(BaseModel):
    """A category the broadcast may have created earlier; it holds no goods of the store."""

    id: UUID
    name: str
    goods: int


class SupplyShelfList(BaseModel):
    """One page of models and the totals of the broadcast, counted in goods."""

    items: list[SupplyShelfModelOut]
    next_cursor: str | None
    total: int
    placed_goods: int
    unplaced_goods: int
    leftovers: list[SupplyLeftoverOut]


class SupplyShelfQueryIn(BaseModel):
    """Which models to show."""

    model_config = ConfigDict(extra="forbid")

    q: Annotated[str, Field(max_length=200)] = ""
    unplaced: bool = False
    limit: Annotated[int, Field(ge=1, le=100)] = 50
    cursor: Annotated[str | None, Field(max_length=600)] = None


class SupplyShelfMoveIn(BaseModel):
    """Where to file goods: some by SKU, or whole models and lines with their future goods.

    `category_id` null keeps the goods without a category; `automatic` drops the correction.
    """

    model_config = ConfigDict(extra="forbid")

    skus: list[SupplySku] = Field(default_factory=list, max_length=500)
    subjects: list[Subject] = Field(default_factory=list, max_length=100)
    category_id: UUID | None = None
    automatic: bool = False

    @model_validator(mode="after")
    def _names_goods_once(self) -> Self:
        if bool(self.skus) == bool(self.subjects):
            message = "name the goods by skus or by subjects"
            raise ValueError(message)
        if self.automatic and self.category_id is not None:
            message = "automatic filing takes no category"
            raise ValueError(message)
        return self

    def move(self) -> ShelfMove:
        """The move the desk applies."""
        return ShelfMove(tuple(self.skus), tuple(self.subjects), self.category_id, self.automatic)


class SupplyShelfMoveOut(BaseModel):
    """How many goods of the broadcast the move reached now."""

    updated: int


def build_supply_shelf_router(
    shelf: SupplyShelf, transactions: Transactions, ports: PortDirectory
) -> APIRouter:
    """Read where the suppliers' goods stand and correct it."""
    router = APIRouter(prefix="/v1/store/supply/categories", tags=["inventory"])
    dependency = require_store(transactions, ports)

    @router.get("")
    async def read_supply_categories(
        query: Annotated[SupplyShelfQueryIn, Query()],
        access: Annotated[StoreAccess, Depends(dependency)],
    ) -> SupplyShelfList:
        """The models of the broadcast with their categories, the unplaced ones first."""
        filters = ShelfFilters(query.q, query.unplaced)
        return _out(await shelf.read(access.account_id, filters, query.cursor, query.limit))

    @router.post("/moves")
    async def move_supply_goods(
        body: SupplyShelfMoveIn, access: Annotated[StoreAccess, Depends(dependency)]
    ) -> SupplyShelfMoveOut:
        """File goods into a category of the store, or return them to automatic filing."""
        return SupplyShelfMoveOut(updated=await shelf.move(access.account_id, body.move()))

    return router


def _out(page: ShelfPage) -> SupplyShelfList:
    return SupplyShelfList.model_validate(page, from_attributes=True)
