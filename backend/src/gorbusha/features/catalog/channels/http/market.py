"""The store market (`/v1/catalog/market*`, G1.5)."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.pagination.page import PageRequest
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.catalog_query import StockFilter
from gorbusha.features.catalog.application.market_query import MarketFilters, MarketSort
from gorbusha.features.catalog.application.market_reads import (
    MarketDetailFacts,
    MarketFacets,
    MarketOfferFacts,
    MarketPageFacts,
    MarketReads,
    MarketRowFacts,
    MarketSupplierFacts,
    SupplierFacts,
)
from gorbusha.features.catalog.channels.http.access import AccountAccess, require_store


class MarketQuery(BaseModel):
    """The market toolbar and its order."""

    q: str | None = None
    suppliers: list[UUID] = Field(default_factory=list)
    categories: list[str] = Field(default_factory=list)
    stock: StockFilter = StockFilter.ALL
    min_price: Decimal | None = None
    max_price: Decimal | None = None
    sort: MarketSort = MarketSort.NAME
    limit: int = Field(default=50, ge=1, le=100)
    cursor: str | None = Field(default=None, max_length=512)


class SupplierOut(BaseModel):
    """The supplier profile a store sees."""

    id: UUID
    name: str
    city: str
    rating: Decimal | None
    delivery_days: int | None
    min_order: int | None
    status: str


class MarketSupplierOut(BaseModel):
    """One supplier of the store's directory."""

    id: UUID
    name: str
    city: str
    status: str
    rating: Decimal | None
    delivery_days: int | None
    min_order: int | None
    products: int
    offers: int
    min_price: Decimal | None
    max_price: Decimal | None
    categories: list[str]
    updated_at: datetime | None


class MarketSupplierList(BaseModel):
    """The real supplier directory."""

    items: list[MarketSupplierOut]


class MarketOfferOut(BaseModel):
    """One of a supplier's prices."""

    id: UUID
    price: Decimal
    stock: int | None
    sku: str | None
    country: str | None
    category_emoji: str | None
    uploaded_at: datetime


class MarketRowOut(BaseModel):
    """One supplier's offer in the market."""

    listing_id: UUID
    catalog_product_id: UUID
    key: str
    name: str
    brand: str
    storage: str | None
    category: str
    price: Decimal
    stock: int | None
    supplier: SupplierOut
    offers_count: int
    supplier_count: int
    updated_at: datetime
    offers: list[MarketOfferOut] = Field(default_factory=list)


class MarketTotalsOut(BaseModel):
    """Counts and price bounds over the filtered market."""

    products: int
    suppliers: int
    min_price: Decimal | None
    max_price: Decimal | None


class MarketCategoryFacetOut(BaseModel):
    """A category and its market rows."""

    value: str
    count: int


class MarketSupplierFacetOut(BaseModel):
    """A supplier and its market rows."""

    value: UUID
    label: str
    count: int


class MarketFacetsOut(BaseModel):
    """The market's filter values and price bounds."""

    categories: list[MarketCategoryFacetOut]
    suppliers: list[MarketSupplierFacetOut]
    min_price: Decimal | None
    max_price: Decimal | None


class MarketPageOut(BaseModel):
    """One page of the market."""

    items: list[MarketRowOut]
    next_cursor: str | None
    totals: MarketTotalsOut
    facets: MarketFacetsOut


class MarketProductOut(BaseModel):
    """The product identity a store sees."""

    product_id: UUID
    key: str
    name: str
    brand: str
    storage: str | None
    category: str


class MarketDetailOut(BaseModel):
    """One supplier's product with every offer."""

    product: MarketProductOut
    price: Decimal
    stock: int | None
    currency: str
    offers: list[MarketOfferOut]
    supplier: SupplierOut


def filters_of(query: MarketQuery) -> MarketFilters:
    return MarketFilters(
        query=query.q,
        suppliers=tuple(query.suppliers),
        categories=tuple(query.categories),
        stock=query.stock,
        min_price=query.min_price,
        max_price=query.max_price,
        sort=query.sort,
    )


def supplier_out(facts: SupplierFacts) -> SupplierOut:
    return SupplierOut(
        id=facts.id,
        name=facts.name,
        city=facts.city,
        rating=facts.rating,
        delivery_days=facts.delivery_days,
        min_order=facts.min_order,
        status=facts.status,
    )


def directory_supplier_out(facts: MarketSupplierFacts) -> MarketSupplierOut:
    return MarketSupplierOut(
        id=facts.id,
        name=facts.name,
        city=facts.city,
        status=facts.status,
        rating=facts.rating,
        delivery_days=facts.delivery_days,
        min_order=facts.min_order,
        products=facts.products,
        offers=facts.offers,
        min_price=facts.min_price,
        max_price=facts.max_price,
        categories=list(facts.categories),
        updated_at=facts.updated_at,
    )


def market_row_out(facts: MarketRowFacts) -> MarketRowOut:
    return MarketRowOut(
        listing_id=facts.listing_id,
        catalog_product_id=facts.catalog_product_id,
        key=facts.key,
        name=facts.name,
        brand=facts.brand,
        storage=facts.storage,
        category=facts.category,
        price=facts.price,
        stock=facts.stock,
        supplier=supplier_out(facts.supplier),
        offers_count=facts.offers_count,
        supplier_count=facts.supplier_count,
        updated_at=facts.updated_at,
        offers=[offer_out(item) for item in facts.offers],
    )


def facets_out(facts: MarketFacets) -> MarketFacetsOut:
    return MarketFacetsOut(
        categories=[
            MarketCategoryFacetOut(value=item.value, count=item.count) for item in facts.categories
        ],
        suppliers=[
            MarketSupplierFacetOut(value=item.value, label=item.label, count=item.count)
            for item in facts.suppliers
        ],
        min_price=facts.min_price,
        max_price=facts.max_price,
    )


def page_out(facts: MarketPageFacts) -> MarketPageOut:
    return MarketPageOut(
        items=[market_row_out(item) for item in facts.items],
        next_cursor=facts.next_cursor,
        totals=MarketTotalsOut(
            products=facts.totals.products,
            suppliers=facts.totals.suppliers,
            min_price=facts.totals.min_price,
            max_price=facts.totals.max_price,
        ),
        facets=facets_out(facts.facets),
    )


def offer_out(facts: MarketOfferFacts) -> MarketOfferOut:
    return MarketOfferOut(
        id=facts.id,
        price=facts.price,
        stock=facts.stock,
        sku=facts.sku,
        country=facts.country,
        category_emoji=facts.category_emoji,
        uploaded_at=facts.uploaded_at,
    )


def detail_out(facts: MarketDetailFacts) -> MarketDetailOut:
    return MarketDetailOut(
        product=MarketProductOut(
            product_id=facts.product_id,
            key=facts.key,
            name=facts.name,
            brand=facts.brand,
            storage=facts.storage,
            category=facts.category,
        ),
        price=facts.price,
        stock=facts.stock,
        currency=facts.currency,
        offers=[offer_out(item) for item in facts.offers],
        supplier=supplier_out(facts.supplier),
    )


def build_market_router(
    reads: MarketReads, transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    """The store's market, its facets and one supplier's product."""
    router = APIRouter(prefix="/v1/catalog", tags=["catalog"])
    dependency = require_store(transactions, ports)

    @router.get("/market")
    async def list_market(
        access: Annotated[AccountAccess, Depends(dependency)],
        query: Annotated[MarketQuery, Query()],
    ) -> MarketPageOut:
        """Supplier offers with sale prices only, filtered and keyset-paged."""
        facts = await reads.rows(
            access.home, filters_of(query), PageRequest(query.limit, query.cursor)
        )
        return page_out(facts)

    @router.get("/market/facets")
    async def market_facets(
        access: Annotated[AccountAccess, Depends(dependency)],
        query: Annotated[MarketQuery, Query()],
    ) -> MarketFacetsOut:
        """The filter values and price bounds of the filtered market."""
        return facets_out(await reads.facets(access.home, filters_of(query)))

    @router.get("/market/suppliers")
    async def list_market_suppliers(
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> MarketSupplierList:
        """Every supplier that has goods in the market, with its range and terms."""
        found = await reads.suppliers(access.home)
        return MarketSupplierList(items=[directory_supplier_out(item) for item in found])

    @router.get("/market/{product_id}")
    async def read_market_product(
        product_id: UUID, access: Annotated[AccountAccess, Depends(dependency)]
    ) -> MarketDetailOut:
        """One supplier's product with every offer, never the purchase price."""
        return detail_out(await reads.detail(access.home, product_id))

    return router
