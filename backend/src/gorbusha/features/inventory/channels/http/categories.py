"""The store's product categories: list, create, rename, delete and bulk-edit them."""

from decimal import Decimal
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.bulk_products import BulkEdit
from gorbusha.features.inventory.application.categories import CategoryFacts, StoreCategories
from gorbusha.features.inventory.application.products import StoreProducts
from gorbusha.features.inventory.channels.http.access import StoreAccess, require_store


class StoreProductCategoryOut(BaseModel):
    """A category of the tree and the products filed into it."""

    id: UUID
    name: str
    parent_id: UUID | None
    products: int = Field(description="Products filed directly into this category.")
    total_products: int = Field(
        description="Products in this category and all of its subcategories."
    )


class StoreProductCategoryList(BaseModel):
    """Every category of the store, stored or imported."""

    items: list[StoreProductCategoryOut]


class StoreProductCategoryIn(BaseModel):
    """The name and optional parent of a category to create."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    parent_id: UUID | None = Field(
        default=None, description="The parent category id; null creates a top-level category."
    )


class StoreProductCategoryRenameIn(BaseModel):
    """A category to rename, move under another parent, or both."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    new_name: str | None = Field(default=None, min_length=1, max_length=120)
    parent_id: UUID | None = Field(
        default=None,
        description="The new parent category id; null moves the category to the top level.",
    )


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


def category_out(facts: CategoryFacts) -> StoreProductCategoryOut:
    """The contract's view of one category."""
    return StoreProductCategoryOut(
        id=facts.id,
        name=facts.name,
        parent_id=facts.parent_id,
        products=facts.products,
        total_products=facts.total_products,
    )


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
        return StoreProductCategoryList(items=[category_out(item) for item in found])

    @router.post("", status_code=201)
    async def create_category(
        access: Annotated[StoreAccess, Depends(dependency)], body: StoreProductCategoryIn
    ) -> StoreProductCategoryOut:
        """Create an empty category, at the top level or inside another category."""
        found = await categories.create(access.account_id, body.name, body.parent_id)
        return category_out(found)

    @router.patch("")
    async def rename_category(
        access: Annotated[StoreAccess, Depends(dependency)],
        body: StoreProductCategoryRenameIn,
    ) -> StoreProductCategoryOut:
        """Rename a category, put it under another parent, or both."""
        found = None
        if body.new_name is not None:
            found = await categories.rename(access.account_id, body.name, body.new_name)
        if "parent_id" in body.model_fields_set:
            found = await categories.move(
                access.account_id,
                found.name if found is not None else body.name,
                body.parent_id,
            )
        if found is None:
            raise AppError("store_category_change_empty", HTTPStatus.UNPROCESSABLE_ENTITY)
        return category_out(found)

    @router.delete("", status_code=HTTPStatus.NO_CONTENT)
    async def delete_category(
        access: Annotated[StoreAccess, Depends(dependency)],
        name: Annotated[str, Query(min_length=1, max_length=120)],
    ) -> None:
        """Delete a category and its subcategories, returning their products to uncategorized."""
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
