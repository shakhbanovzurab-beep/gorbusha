"""The supplier's catalogue rows as the API answers them: rows, totals and facets."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.features.catalog.application.catalog_facts import (
    BestOfferFacts,
    CatalogPageFacts,
    CatalogRowFacts,
)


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
