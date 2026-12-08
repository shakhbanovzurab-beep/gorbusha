"""The store's product categories: `GET/POST /v1/store/product-categories` (2026-12-08)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.categories import StoreCategories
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


def build_categories_router(
    categories: StoreCategories, transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    """List and create the categories used to file the store's products."""
    router = APIRouter(prefix="/v1/store/product-categories", tags=["inventory"])
    dependency = require_store(transactions, ports)

    @router.get("")
    async def list_categories(
        access: Annotated[StoreAccess, Depends(dependency)],
    ) -> StoreProductCategoryList:
        """Every stored category and every category imported with a product."""
        found = await categories.list(access.home, access.account_id)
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
        found = await categories.create(access.home, access.account_id, body.name)
        return StoreProductCategoryOut(name=found.name, products=found.products)

    return router
