"""The store's product categories: list, create, rename, delete and bulk-edit them."""

from decimal import Decimal
from http import HTTPStatus
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.bulk_products import BulkEdit
from gorbusha.features.inventory.application.categories import StoreCategories
from gorbusha.features.inventory.application.products import StoreProducts
from gorbusha.features.inventory.channels.http.access import StoreAccess, require_store


class StoreProductCategoryOut(BaseModel):
    """A category and the number of products currently in it."""

    name: str
    products: int


class StoreProductCategoryList(BaseModel):
    """Every category of the store, stored or imported."""

    items: list[StoreProductCategoryOut]


class StoreProductCategoryIn(BaseModel):
    """The name of a category to create."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)


class StoreProductCategoryRenameIn(BaseModel):
    """The current and new names of a category to rename."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    new_name: str = Field(min_length=1, max_length=120)


class StoreProductCategoryBulkIn(BaseModel):
    """A bulk edit of every product in one category."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    markup_percent: Decimal | None = Field(default=None, ge=0, le=10000)
    stock: int | None = Field(default=None, ge=0, le=999999)
    category: str | None = Field(default=None, max_length=120)


class StoreProductCategoryBulkOut(BaseModel):
    """How many products the category edit changed."""

    updated: int


def build_categories_router(
    categories: StoreCategories,
    products: StoreProducts,
    transactions: Transactions,
    ports: PortDirectory,
) -> APIRouter:
    """List, create, rename, delete and bulk-edit the categories of store products."""
    router = APIRouter(prefix="/v1/store/product-categories", tags=["inventory"])
    dependency = require_store(transactions, ports)

    @router.get("")
    async def list_categories(
        access: Annotated[StoreAccess, Depends(dependency)],
    ) -> StoreProductCategoryList:
        """Every stored category and every category imported with a product."""
        found = await categories.list(access.account_id)
        return StoreProductCategoryList(
            items=[
                StoreProductCategoryOut(name=item.name, products=item.products) for item in found
            ]
        )

    @router.post("", status_code=201)
    async def create_category(
        access: Annotated[StoreAccess, Depends(dependency)], body: StoreProductCategoryIn
    ) -> StoreProductCategoryOut:
        """Create an empty category the store can then file products into."""
        found = await categories.create(access.account_id, body.name)
        return StoreProductCategoryOut(name=found.name, products=found.products)

    @router.patch("")
    async def rename_category(
        access: Annotated[StoreAccess, Depends(dependency)],
        body: StoreProductCategoryRenameIn,
    ) -> StoreProductCategoryOut:
        """Rename a category and move every product carrying it to the new name."""
        found = await categories.rename(access.account_id, body.name, body.new_name)
        return StoreProductCategoryOut(name=found.name, products=found.products)

    @router.delete("", status_code=HTTPStatus.NO_CONTENT)
    async def delete_category(
        access: Annotated[StoreAccess, Depends(dependency)],
        name: Annotated[str, Query(min_length=1, max_length=120)],
    ) -> None:
        """Delete a category, returning its products to «Без категории»."""
        await categories.delete(access.account_id, name)

    @router.post("/bulk")
    async def bulk_edit_category(
        access: Annotated[StoreAccess, Depends(dependency)],
        body: StoreProductCategoryBulkIn,
    ) -> StoreProductCategoryBulkOut:
        """Apply a bulk price, stock or category edit to every product of one category."""
        updated = await products.bulk_update_category(
            access.account_id,
            body.name,
            BulkEdit(
                markup_percent=body.markup_percent,
                stock=body.stock,
                category=body.category,
            ),
        )
        return StoreProductCategoryBulkOut(updated=updated)

    return router
