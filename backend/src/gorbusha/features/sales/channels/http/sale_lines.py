"""`PUT /v1/sales/{sale_id}/items`: what a sale awaiting payment should consist of."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.features.sales.application.composition import (
    MAX_LINES,
    AddedLine,
    Composition,
    KeptLine,
)
from gorbusha.features.sales.application.manage import SalesManage
from gorbusha.features.sales.channels.http.access import SalesAccess, SalesDependency
from gorbusha.features.sales.channels.http.sale_shape import SaleOut, sale_out

Quantity = Annotated[int, Field(ge=1, le=9999)]


class KeptSaleLineIn(BaseModel):
    """A line the sale already has, by its id, with its quantity."""

    model_config = ConfigDict(extra="forbid")

    id: UUID
    quantity: Quantity


class AddedSaleLineIn(BaseModel):
    """A good to add by its SKU; the server takes its price from the store's assortment."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    sku: str = Field(min_length=1, max_length=120)
    name: str = Field(min_length=1, max_length=300)
    quantity: Quantity


class SaleLinesIn(BaseModel):
    """The whole composition: an existing line that is not listed is removed."""

    model_config = ConfigDict(extra="forbid")

    items: list[KeptSaleLineIn] = Field(max_length=MAX_LINES)
    added: list[AddedSaleLineIn] = Field(default=[], max_length=MAX_LINES)

    def composition(self) -> Composition:
        """The body as the application takes it."""
        return Composition(
            kept=tuple(KeptLine(item.id, item.quantity) for item in self.items),
            added=tuple(AddedLine(item.sku, item.name, item.quantity) for item in self.added),
        )


def add_lines_route(router: APIRouter, manage: SalesManage, dependency: SalesDependency) -> None:
    """Register the route that edits a sale's lines on the sales router."""

    @router.put("/{sale_id}/items")
    async def edit_sale_items(
        sale_id: UUID,
        body: SaleLinesIn,
        access: Annotated[SalesAccess, Depends(dependency)],
    ) -> SaleOut:
        """Replace the lines of a sale awaiting payment; a bot buyer is told of the change."""
        return sale_out(await manage.edit_lines(access.account_id, sale_id, body.composition()))
