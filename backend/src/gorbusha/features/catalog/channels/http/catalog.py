"""The supplier's catalogue on `/v1/catalog/*`: its products, vendors and price lists (G1.2)."""

from dataclasses import dataclass
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.pagination.page import PageRequest
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.catalog_query import (
    CatalogFilters,
    CatalogSort,
    StockFilter,
)
from gorbusha.features.catalog.application.catalog_reads import CatalogReads
from gorbusha.features.catalog.application.price_list_reads import PriceListReads
from gorbusha.features.catalog.application.price_lists import PriceLists
from gorbusha.features.catalog.application.product_edits import ProductEdits
from gorbusha.features.catalog.application.vendor_reads import VendorReads
from gorbusha.features.catalog.application.vendors import Vendors
from gorbusha.features.catalog.channels.http.access import (
    AccountAccess,
    PricesDependency,
    require_prices,
)
from gorbusha.features.catalog.channels.http.catalog_analytics import (
    CatalogAnalyticsOut,
    analytics_out,
)
from gorbusha.features.catalog.channels.http.catalog_detail import (
    CatalogDetailOut,
    detail_out_product,
)
from gorbusha.features.catalog.channels.http.catalog_rows import CatalogPageOut, page_out
from gorbusha.features.catalog.channels.http.offer_edit_in import CatalogOfferEditIn
from gorbusha.features.catalog.channels.http.price_lists import (
    price_list_read_routes,
    price_list_write_routes,
)
from gorbusha.features.catalog.channels.http.vendors import vendor_routes
from gorbusha.features.catalog.domain.categories import ProductCategory


class CatalogQuery(BaseModel):
    """The catalogue toolbar and its order."""

    q: str | None = None
    categories: list[str] = Field(default_factory=list)
    vendors: list[UUID] = Field(default_factory=list)
    stock: StockFilter = StockFilter.ALL
    min_price: Decimal | None = None
    max_price: Decimal | None = None
    min_offers: int = Field(default=1, ge=0)
    price_list_id: UUID | None = None
    sort: CatalogSort = CatalogSort.NAME
    limit: int = Field(default=50, ge=1, le=100)
    cursor: str | None = Field(default=None, max_length=512)


@dataclass(frozen=True, slots=True)
class CatalogWrites:
    """What the supplier's screens change: vendors, price lists and products."""

    vendors: Vendors
    price_lists: PriceLists
    products: ProductEdits


def build_catalog_router(
    reads: CatalogReads, writes: CatalogWrites, transactions: Transactions, ports: PortDirectory
) -> APIRouter:
    """The supplier's catalogue, vendors and price lists."""
    router = APIRouter(prefix="/v1/catalog", tags=["catalog"])
    dependency = require_prices(transactions, ports)
    vendor_routes(router, VendorReads(transactions), writes.vendors, dependency)
    price_list_read_routes(router, PriceListReads(transactions), dependency)
    price_list_write_routes(router, writes.price_lists, dependency)
    _product_routes(router, reads, writes.products, dependency)
    return router


class CatalogProductEditIn(BaseModel):
    """What the Excel-like catalogue may change in a product by hand."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, Field(min_length=1, max_length=300)] | None = None
    brand: Annotated[str, Field(max_length=120)] | None = None
    category: ProductCategory | None = None
    storage: str | None = Field(default=None, max_length=32)
    color: str | None = Field(default=None, max_length=60)
    purchase: Decimal | None = Field(default=None, ge=0)
    sale: Decimal | None = Field(default=None, ge=0)
    stock: int | None = Field(default=None, ge=0)
    preferred_price_list_id: UUID | None = None
    preferred_place: str | None = Field(default=None, max_length=80)
    country_preferences: dict[str, UUID | None] | None = None


def _product_routes(
    router: APIRouter,
    reads: CatalogReads,
    edits: ProductEdits,
    dependency: PricesDependency,
) -> None:
    @router.get("/analytics")
    async def read_analytics(
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> CatalogAnalyticsOut:
        """The catalogue's charts: offers, supplier wins and the price spread."""
        return analytics_out(await reads.analytics(access.account_id))

    @router.get("/products")
    async def list_products(
        access: Annotated[AccountAccess, Depends(dependency)],
        query: Annotated[CatalogQuery, Query()],
    ) -> CatalogPageOut:
        """The supplier's catalogue, filtered and paged by its sort key."""
        filters = CatalogFilters(
            query=query.q,
            categories=tuple(query.categories),
            vendors=tuple(query.vendors),
            stock=query.stock,
            min_price=query.min_price,
            max_price=query.max_price,
            min_offers=query.min_offers,
            price_list_id=query.price_list_id,
            sort=query.sort,
        )
        facts = await reads.products(
            access.account_id,
            filters,
            PageRequest(query.limit, query.cursor),
        )
        return page_out(facts)

    @router.get("/products/by-key")
    async def read_product(
        key: Annotated[str, Query(min_length=1, max_length=400)],
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> CatalogDetailOut:
        """One product with its offers and price history."""
        return detail_out_product(await reads.product(access.account_id, key))

    @router.patch("/products/by-key")
    async def edit_product(
        key: Annotated[str, Query(min_length=1, max_length=400)],
        body: CatalogProductEditIn,
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> CatalogDetailOut:
        """Edit the product's category, storage or colour; the name and brand stay imported."""
        changes = body.model_dump(exclude_unset=True)
        for field in ("category", "name", "brand", "purchase", "sale", "stock"):
            if changes.get(field) is None:
                changes.pop(field, None)
        # `preferred_price_list_id: null` — «показывать самое дешёвое» — остаётся в changes.
        await edits.update(access.account_id, key, changes)
        return detail_out_product(await reads.product(access.account_id, key))

    @router.patch("/offers/{offer_id}")
    async def edit_offer(
        offer_id: UUID,
        body: CatalogOfferEditIn,
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> CatalogDetailOut:
        """Change the country or the supplier of one offer; the product listing is rebuilt."""
        key = await edits.update_offer(
            access.account_id, offer_id, body.model_dump(exclude_unset=True)
        )
        return detail_out_product(await reads.product(access.account_id, key))
