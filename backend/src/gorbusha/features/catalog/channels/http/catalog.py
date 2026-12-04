"""The supplier's vendors and price lists (`/v1/catalog/*`, G1.2)."""

from datetime import datetime
from decimal import Decimal
from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.pagination.page import PageRequest
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.catalog_query import (
    CatalogFilters,
    CatalogSort,
    StockFilter,
)
from gorbusha.features.catalog.application.catalog_reads import (
    BestOfferFacts,
    CatalogAnalyticsFacts,
    CatalogDetailFacts,
    CatalogPageFacts,
    CatalogReads,
    CatalogRowFacts,
    OfferFacts,
)
from gorbusha.features.catalog.application.price_lists import (
    ImportFacts,
    PriceListDraft,
    PriceListFacts,
    PriceLists,
)
from gorbusha.features.catalog.application.price_lists import (
    PriceListDetail as PriceListDetailFacts,
)
from gorbusha.features.catalog.application.product_edits import ProductEdits
from gorbusha.features.catalog.application.vendors import VendorFacts, Vendors
from gorbusha.features.catalog.channels.http.access import (
    AccountAccess,
    PricesDependency,
    require_prices,
)
from gorbusha.features.catalog.domain.categories import ProductCategory
from gorbusha.features.catalog.domain.imports import PriceListKind, PriceListStatus


class VendorOut(BaseModel):
    """An upstream vendor with what it brought to the catalogue."""

    id: UUID
    name: str
    price_lists: int
    offers: int
    last_uploaded_at: datetime | None


class VendorIn(BaseModel):
    """A new vendor's name."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, Field(min_length=1, max_length=120)]


class VendorRenameIn(BaseModel):
    """The new name of an existing vendor."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, Field(min_length=1, max_length=120)]


class VendorList(BaseModel):
    """The account's vendors."""

    items: list[VendorOut]


class ImportOut(BaseModel):
    """One parse run."""

    status: str
    stats: dict[str, object]
    errors: list[dict[str, object]]
    started_at: datetime
    finished_at: datetime | None


class PriceListOut(BaseModel):
    """A price list as the supplier's screen lists it."""

    id: UUID
    vendor_id: UUID
    vendor_name: str
    kind: str
    file_name: str
    file_size: int
    comment: str
    status: str
    items_count: int
    error_code: str | None
    uploaded_at: datetime
    processed_at: datetime | None


class PriceListList(BaseModel):
    """The account's price lists."""

    items: list[PriceListOut]


class PriceListDetailOut(BaseModel):
    """A price list and its recent runs."""

    price_list: PriceListOut
    imports: list[ImportOut]


class PriceListIn(BaseModel):
    """A new price list: the vendor, the kind, the claimed upload and a comment."""

    model_config = ConfigDict(extra="forbid")

    vendor_id: UUID
    kind: PriceListKind
    upload_id: UUID
    comment: Annotated[str, Field(max_length=2000)] = ""


class ReplaceIn(BaseModel):
    """The replacement upload."""

    model_config = ConfigDict(extra="forbid")

    upload_id: UUID


class VendorChangeIn(BaseModel):
    """Move a price list to another supplier."""

    model_config = ConfigDict(extra="forbid")

    vendor_id: UUID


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


class BestOfferOut(BaseModel):
    """The cheapest in-stock offer of a catalogue row."""

    id: UUID
    price_list_id: UUID
    vendor_id: UUID
    vendor: str
    country: str | None
    category_emoji: str | None
    place_key: str
    price: Decimal
    stock: int | None
    sku: str | None
    uploaded_at: datetime


class MarkupOut(BaseModel):
    """The markup that produced the sale price."""

    kind: str
    value: Decimal
    source: str | None


class CatalogRowOut(BaseModel):
    """One product in the supplier's catalogue."""

    key: str
    name: str
    brand: str
    storage: str | None
    color: str | None
    category: str
    preferred_price_list_id: UUID | None
    preferred_place: str | None
    country_preferences: dict[str, str | None] = Field(default_factory=dict)
    offers_count: int
    overlap_vendors: int
    best_offer: BestOfferOut
    purchase: Decimal
    sale: Decimal
    margin: Decimal
    margin_percent: Decimal
    markup: MarkupOut
    stock: int | None
    updated_at: datetime


class CatalogTotalsOut(BaseModel):
    """Counts over the filtered catalogue."""

    products: int
    offers: int
    in_stock: int
    out_of_stock: int


class CategoryFacetOut(BaseModel):
    """A category and its product count."""

    value: str
    count: int


class VendorFacetOut(BaseModel):
    """A vendor and its product count."""

    value: UUID
    label: str
    count: int


class CatalogFacetsOut(BaseModel):
    """The filter values of the catalogue."""

    categories: list[CategoryFacetOut]
    vendors: list[VendorFacetOut]


class CatalogPageOut(BaseModel):
    """One page of the supplier's catalogue."""

    items: list[CatalogRowOut]
    next_cursor: str | None
    totals: CatalogTotalsOut
    facets: CatalogFacetsOut


class SupplierStatOut(BaseModel):
    """How often a supplier wins the cheapest offer."""

    name: str
    wins: int
    offers: int


class CountryStatOut(BaseModel):
    """How many offers a country brought and how often one was the cheapest."""

    code: str
    wins: int
    offers: int


class OpportunityOut(BaseModel):
    """A product whose offers differ in price."""

    name: str
    best: Decimal
    highest: Decimal
    spread: Decimal
    margin_percent: Decimal


class CatalogAnalyticsOut(BaseModel):
    """The aggregates behind the catalogue's analytics tab."""

    products: int
    offers: int
    suppliers: int
    in_stock: int
    average_margin_percent: Decimal
    savings: Decimal
    suppliers_top: list[SupplierStatOut]
    countries_top: list[CountryStatOut]
    opportunities: list[OpportunityOut]


class OfferOut(BaseModel):
    """One offer of a product."""

    id: UUID
    vendor_id: UUID
    vendor: str
    price: Decimal
    stock: int | None
    sku: str | None
    country: str | None
    category_emoji: str | None
    place_key: str
    price_list_id: UUID
    uploaded_at: datetime


class ProductIdentityOut(BaseModel):
    """The product's stable identity and category."""

    key: str
    name: str
    brand: str
    storage: str | None
    color: str | None
    category: str
    preferred_price_list_id: UUID | None
    preferred_place: str | None
    country_preferences: dict[str, str | None] = Field(default_factory=dict)


class CatalogDetailOut(BaseModel):
    """A product and every offer of it."""

    best_offer_id: UUID
    product: ProductIdentityOut
    offers: list[OfferOut]
    history: list[OfferOut]
    markup: MarkupOut
    purchase: Decimal
    sale: Decimal
    margin: Decimal
    margin_percent: Decimal
    stock: int | None
    updated_at: datetime


def vendor_out(facts: VendorFacts) -> VendorOut:
    return VendorOut(
        id=facts.id,
        name=facts.name,
        price_lists=facts.price_lists,
        offers=facts.offers,
        last_uploaded_at=facts.last_uploaded_at,
    )


def import_out(facts: ImportFacts) -> ImportOut:
    return ImportOut(
        status=facts.status,
        stats=facts.stats,
        errors=facts.errors,
        started_at=facts.started_at,
        finished_at=facts.finished_at,
    )


def price_list_out(facts: PriceListFacts) -> PriceListOut:
    return PriceListOut(
        id=facts.id,
        vendor_id=facts.vendor_id,
        vendor_name=facts.vendor_name,
        kind=facts.kind,
        file_name=facts.file_name,
        file_size=facts.file_size,
        comment=facts.comment,
        status=facts.status,
        items_count=facts.items_count,
        error_code=facts.error_code,
        uploaded_at=facts.uploaded_at,
        processed_at=facts.processed_at,
    )


def detail_out(facts: PriceListDetailFacts) -> PriceListDetailOut:
    return PriceListDetailOut(
        price_list=price_list_out(facts.price_list),
        imports=[import_out(item) for item in facts.imports],
    )


def best_out(facts: BestOfferFacts) -> BestOfferOut:
    return BestOfferOut(
        id=facts.id,
        price_list_id=facts.price_list_id,
        vendor_id=facts.vendor_id,
        vendor=facts.vendor,
        country=facts.country,
        category_emoji=facts.category_emoji,
        place_key=facts.place_key,
        price=facts.price,
        stock=facts.stock,
        sku=facts.sku,
        uploaded_at=facts.uploaded_at,
    )


def markup_out(kind: str, value: Decimal, source: str | None) -> MarkupOut:
    return MarkupOut(kind=kind, value=value, source=source)


def row_out(facts: CatalogRowFacts) -> CatalogRowOut:
    return CatalogRowOut(
        key=facts.key,
        name=facts.name,
        brand=facts.brand,
        storage=facts.storage,
        color=facts.color,
        category=facts.category,
        preferred_price_list_id=facts.preferred_price_list_id,
        preferred_place=facts.preferred_place,
        country_preferences=facts.country_preferences,
        offers_count=facts.offers_count,
        overlap_vendors=facts.overlap_vendors,
        best_offer=best_out(facts.best_offer),
        purchase=facts.purchase,
        sale=facts.sale,
        margin=facts.margin,
        margin_percent=facts.margin_percent,
        markup=markup_out(facts.markup_kind, facts.markup_value, facts.markup_source),
        stock=facts.stock,
        updated_at=facts.updated_at,
    )


def offer_out(facts: OfferFacts) -> OfferOut:
    return OfferOut(
        id=facts.id,
        vendor_id=facts.vendor_id,
        vendor=facts.vendor,
        price=facts.price,
        stock=facts.stock,
        sku=facts.sku,
        country=facts.country,
        category_emoji=facts.category_emoji,
        place_key=facts.place_key,
        price_list_id=facts.price_list_id,
        uploaded_at=facts.uploaded_at,
    )


def page_out(facts: CatalogPageFacts) -> CatalogPageOut:
    return CatalogPageOut(
        items=[row_out(item) for item in facts.items],
        next_cursor=facts.next_cursor,
        totals=CatalogTotalsOut(
            products=facts.totals.products,
            offers=facts.totals.offers,
            in_stock=facts.totals.in_stock,
            out_of_stock=facts.totals.out_of_stock,
        ),
        facets=CatalogFacetsOut(
            categories=[
                CategoryFacetOut(value=item.value, count=item.count)
                for item in facts.facets.categories
            ],
            vendors=[
                VendorFacetOut(value=item.value, label=item.label, count=item.count)
                for item in facts.facets.vendors
            ],
        ),
    )


def analytics_out(facts: CatalogAnalyticsFacts) -> CatalogAnalyticsOut:
    return CatalogAnalyticsOut(
        products=facts.products,
        offers=facts.offers,
        suppliers=facts.suppliers,
        in_stock=facts.in_stock,
        average_margin_percent=facts.average_margin_percent,
        savings=facts.savings,
        suppliers_top=[
            SupplierStatOut(name=item.name, wins=item.wins, offers=item.offers)
            for item in facts.suppliers_top
        ],
        countries_top=[
            CountryStatOut(code=item.code, wins=item.wins, offers=item.offers)
            for item in facts.countries_top
        ],
        opportunities=[
            OpportunityOut(
                name=item.name,
                best=item.best,
                highest=item.highest,
                spread=item.spread,
                margin_percent=item.margin_percent,
            )
            for item in facts.opportunities
        ],
    )


def detail_out_product(facts: CatalogDetailFacts) -> CatalogDetailOut:
    return CatalogDetailOut(
        best_offer_id=facts.best_offer_id,
        product=ProductIdentityOut(
            key=facts.key,
            name=facts.name,
            brand=facts.brand,
            storage=facts.storage,
            color=facts.color,
            category=facts.category,
            preferred_price_list_id=facts.preferred_price_list_id,
            preferred_place=facts.preferred_place,
            country_preferences=facts.country_preferences,
        ),
        offers=[offer_out(item) for item in facts.offers],
        history=[offer_out(item) for item in facts.history],
        markup=markup_out(facts.markup_kind, facts.markup_value, facts.markup_source),
        purchase=facts.purchase,
        sale=facts.sale,
        margin=facts.margin,
        margin_percent=facts.margin_percent,
        stock=facts.stock,
        updated_at=facts.updated_at,
    )


def build_catalog_router(  # noqa: PLR0913, PLR0917
    vendors: Vendors,
    price_lists: PriceLists,
    reads: CatalogReads,
    edits: ProductEdits,
    transactions: HomeTransactions,
    ports: PortDirectory,
) -> APIRouter:
    """The supplier's catalogue, vendors and price lists."""
    router = APIRouter(prefix="/v1/catalog", tags=["catalog"])
    dependency = require_prices(transactions, ports)
    _vendor_routes(router, vendors, dependency)
    _price_list_read_routes(router, price_lists, dependency)
    _price_list_write_routes(router, price_lists, dependency)
    _product_routes(router, reads, edits, dependency)
    return router


def _vendor_routes(router: APIRouter, vendors: Vendors, dependency: PricesDependency) -> None:
    @router.get("/vendors")
    async def list_vendors(
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> VendorList:
        """The account's upstream vendors, by name."""
        found = await vendors.list(access.home, access.account_id)
        return VendorList(items=[vendor_out(item) for item in found])

    @router.post("/vendors", status_code=HTTPStatus.CREATED)
    async def create_vendor(
        body: VendorIn, access: Annotated[AccountAccess, Depends(dependency)]
    ) -> VendorOut:
        """Create a vendor unique by normalized name inside the account."""
        return vendor_out(await vendors.create(access.home, access.account_id, body.name))

    @router.patch("/vendors/{vendor_id}")
    async def rename_vendor(
        vendor_id: UUID,
        body: VendorRenameIn,
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> VendorOut:
        """Rename a vendor; its price lists and offers stay."""
        return vendor_out(
            await vendors.rename(access.home, access.account_id, vendor_id, body.name)
        )

    @router.delete("/vendors/{vendor_id}", status_code=HTTPStatus.NO_CONTENT)
    async def delete_vendor(
        vendor_id: UUID, access: Annotated[AccountAccess, Depends(dependency)]
    ) -> Response:
        """Remove a vendor with its price lists; products shared with others stay."""
        await vendors.delete(access.home, access.account_id, vendor_id)
        return Response(status_code=HTTPStatus.NO_CONTENT)


def _price_list_read_routes(
    router: APIRouter, price_lists: PriceLists, dependency: PricesDependency
) -> None:
    @router.get("/price-lists")
    async def list_price_lists(
        access: Annotated[AccountAccess, Depends(dependency)],
        kind: PriceListKind | None = None,
        vendor_id: UUID | None = None,
        status: PriceListStatus | None = None,
    ) -> PriceListList:
        """The account's price lists, newest first."""
        found = await price_lists.list(
            access.home,
            access.account_id,
            kind=None if kind is None else kind.value,
            vendor_id=vendor_id,
            status=None if status is None else status.value,
        )
        return PriceListList(items=[price_list_out(item) for item in found])

    @router.get("/price-lists/{price_list_id}")
    async def read_price_list(
        price_list_id: UUID, access: Annotated[AccountAccess, Depends(dependency)]
    ) -> PriceListDetailOut:
        """The list, its counts and its five latest runs."""
        return detail_out(await price_lists.detail(access.home, access.account_id, price_list_id))


def _price_list_write_routes(
    router: APIRouter, price_lists: PriceLists, dependency: PricesDependency
) -> None:
    @router.post("/price-lists", status_code=HTTPStatus.ACCEPTED)
    async def create_price_list(
        body: PriceListIn, access: Annotated[AccountAccess, Depends(dependency)]
    ) -> PriceListOut:
        """Claim the upload and queue its parse."""
        facts = await price_lists.create(
            access.home,
            access.account_id,
            access.user_id,
            PriceListDraft(body.vendor_id, body.kind, body.upload_id, body.comment),
        )
        return price_list_out(facts)

    @router.put("/price-lists/{price_list_id}/file", status_code=HTTPStatus.ACCEPTED)
    async def replace_price_list(
        price_list_id: UUID,
        body: ReplaceIn,
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> PriceListOut:
        """Replace the file; the new parse keeps the old offers until it succeeds."""
        facts = await price_lists.replace(
            access.home,
            access.account_id,
            access.user_id,
            price_list_id,
            body.upload_id,
        )
        return price_list_out(facts)

    @router.patch("/price-lists/{price_list_id}/vendor")
    async def reassign_price_list(
        price_list_id: UUID,
        body: VendorChangeIn,
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> PriceListOut:
        """Move the list and its offers to another supplier."""
        facts = await price_lists.reassign(
            access.home,
            access.account_id,
            access.user_id,
            price_list_id,
            body.vendor_id,
        )
        return price_list_out(facts)

    @router.post("/price-lists/{price_list_id}/refresh", status_code=HTTPStatus.ACCEPTED)
    async def refresh_price_list(
        price_list_id: UUID,
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> PriceListOut:
        """Parse the stored file again without uploading it."""
        facts = await price_lists.refresh(
            access.home, access.account_id, access.user_id, price_list_id
        )
        return price_list_out(facts)

    @router.delete("/price-lists/{price_list_id}", status_code=HTTPStatus.NO_CONTENT)
    async def delete_price_list(
        price_list_id: UUID, access: Annotated[AccountAccess, Depends(dependency)]
    ) -> Response:
        """Remove the list and the offers it brought."""
        await price_lists.delete(access.home, access.account_id, price_list_id)
        return Response(status_code=HTTPStatus.NO_CONTENT)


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


class CatalogOfferEditIn(BaseModel):
    """The country and the supplier of one offer, as the Excel-like sheet edits them."""

    model_config = ConfigDict(extra="forbid")

    country: str | None = Field(default=None, max_length=8)
    vendor_id: UUID | None = None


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
        return analytics_out(await reads.analytics(access.home, access.account_id))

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
            access.home,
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
        return detail_out_product(await reads.product(access.home, access.account_id, key))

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
        await edits.update(access.home, access.account_id, key, changes)
        return detail_out_product(await reads.product(access.home, access.account_id, key))

    @router.patch("/offers/{offer_id}")
    async def edit_offer(
        offer_id: UUID,
        body: CatalogOfferEditIn,
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> CatalogDetailOut:
        """Change the country or the supplier of one offer; the product listing is rebuilt."""
        key = await edits.update_offer(
            access.home, access.account_id, offer_id, body.model_dump(exclude_unset=True)
        )
        return detail_out_product(await reads.product(access.home, access.account_id, key))
