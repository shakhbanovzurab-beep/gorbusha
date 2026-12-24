"""The supplier's catalogue as the slice's channels read it: rows, a product, totals, charts."""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID


@dataclass(frozen=True, slots=True)
class BestOfferFacts:
    """One offer of a catalogue row: its cheapest one, or any other in the bulk read."""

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


@dataclass(frozen=True, slots=True)
class CatalogRowFacts:
    """One product as the supplier's catalogue table shows it."""

    key: str
    name: str
    brand: str
    storage: str | None
    color: str | None
    category: str
    preferred_price_list_id: UUID | None
    preferred_place: str | None
    country_preferences: dict[str, str | None]
    offers_count: int
    overlap_vendors: int
    best_offer: BestOfferFacts
    purchase: Decimal
    sale: Decimal
    margin: Decimal
    margin_percent: Decimal
    markup_kind: str
    markup_value: Decimal
    markup_source: str | None
    stock: int | None
    updated_at: datetime
    # Все предложения читает только общий снимок; постраничное чтение оставляет их пустыми.
    offers: tuple[BestOfferFacts, ...] = ()


@dataclass(frozen=True, slots=True)
class CategoryFacet:
    """A category and how many products have it."""

    value: str
    count: int


@dataclass(frozen=True, slots=True)
class VendorFacet:
    """A vendor and how many products it offers."""

    value: UUID
    label: str
    count: int


@dataclass(frozen=True, slots=True)
class CatalogTotals:
    """The counts over the filtered catalogue."""

    products: int
    offers: int
    in_stock: int
    out_of_stock: int


@dataclass(frozen=True, slots=True)
class CatalogFacets:
    """The filter values of the catalogue."""

    categories: tuple[CategoryFacet, ...]
    vendors: tuple[VendorFacet, ...]


@dataclass(frozen=True, slots=True)
class CatalogPageFacts:
    """One page of the catalogue."""

    items: tuple[CatalogRowFacts, ...]
    next_cursor: str | None
    totals: CatalogTotals
    facets: CatalogFacets


@dataclass(frozen=True, slots=True)
class OfferFacts:
    """One offer of a product."""

    id: UUID
    vendor_id: UUID
    vendor: str
    price: Decimal
    currency: str
    stock: int | None
    sku: str | None
    country: str | None
    category_emoji: str | None
    place_key: str
    price_list_id: UUID
    uploaded_at: datetime
    sale: Decimal | None = None
    margin: Decimal | None = None
    margin_percent: Decimal | None = None


@dataclass(frozen=True, slots=True)
class CatalogDetailFacts:
    """A product and every offer of it."""

    best_offer_id: UUID
    key: str
    name: str
    brand: str
    storage: str | None
    color: str | None
    category: str
    preferred_price_list_id: UUID | None
    preferred_place: str | None
    country_preferences: dict[str, str | None]
    offers: tuple[OfferFacts, ...]
    history: tuple[OfferFacts, ...]
    purchase: Decimal
    sale: Decimal
    margin: Decimal
    margin_percent: Decimal
    markup_kind: str
    markup_value: Decimal
    markup_source: str | None
    stock: int | None
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class SupplierStatFacts:
    """How often a vendor offers a product and how often it is the cheapest."""

    name: str
    wins: int
    offers: int


@dataclass(frozen=True, slots=True)
class CountryStatFacts:
    """How many offers a country brought and how often one of them was the cheapest."""

    code: str
    wins: int
    offers: int


@dataclass(frozen=True, slots=True)
class OpportunityFacts:
    """A product whose offers differ in price: the room between the cheapest and the dearest."""

    name: str
    best: Decimal
    highest: Decimal
    spread: Decimal
    margin_percent: Decimal


@dataclass(frozen=True, slots=True)
class CatalogAnalyticsFacts:
    """The catalogue's aggregates for the analytics tab."""

    products: int
    offers: int
    suppliers: int
    in_stock: int
    average_margin_percent: Decimal
    savings: Decimal
    suppliers_top: tuple[SupplierStatFacts, ...]
    countries_top: tuple[CountryStatFacts, ...]
    opportunities: tuple[OpportunityFacts, ...]
