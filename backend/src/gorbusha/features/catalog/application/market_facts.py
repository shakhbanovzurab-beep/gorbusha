"""The market's read shapes: a supplier's offers as the store market sees them (G1.5)."""

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from gorbusha.features.catalog.domain.sameness import sameness_key


@dataclass(frozen=True, slots=True)
class SupplierFacts:
    """The supplier profile a store sees on a market row."""

    id: UUID
    name: str
    city: str
    rating: Decimal | None
    min_order: int | None
    status: str


@dataclass(frozen=True, slots=True)
class MarketRowFacts:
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
    currency: str
    sku: str | None
    supplier: SupplierFacts
    offers_count: int
    supplier_count: int
    updated_at: datetime
    country_preferences: dict[str, str | None] = field(default_factory=dict)
    offers: tuple[MarketOfferFacts, ...] = ()
    color: str | None = None

    @property
    def sameness(self) -> str:
        """The key it shares with every other supplier's identical product (ADR 0097)."""
        return sameness_key(self.brand, self.name, self.storage, self.color)


@dataclass(frozen=True, slots=True)
class MarketOfferFacts:
    """One price of a supplier's product."""

    id: UUID
    price: Decimal
    stock: int | None
    sku: str | None
    country: str | None
    category_emoji: str | None
    uploaded_at: datetime


@dataclass(frozen=True, slots=True)
class MarketCategoryFacet:
    """A category and its market rows."""

    value: str
    count: int


@dataclass(frozen=True, slots=True)
class MarketSupplierFacet:
    """A supplier and its market rows."""

    value: UUID
    label: str
    count: int


@dataclass(frozen=True, slots=True)
class MarketTotals:
    """Counts and price bounds over the filtered market."""

    products: int
    suppliers: int
    min_price: Decimal | None
    max_price: Decimal | None


@dataclass(frozen=True, slots=True)
class MarketFacets:
    """The market's filter values."""

    categories: tuple[MarketCategoryFacet, ...]
    suppliers: tuple[MarketSupplierFacet, ...]
    min_price: Decimal | None
    max_price: Decimal | None


@dataclass(frozen=True, slots=True)
class MarketPageFacts:
    """One page of the market."""

    items: tuple[MarketRowFacts, ...]
    next_cursor: str | None
    totals: MarketTotals
    facets: MarketFacets


@dataclass(frozen=True, slots=True)
class MarketDetailFacts:
    """One supplier's product with its offers."""

    product_id: UUID
    key: str
    name: str
    brand: str
    storage: str | None
    category: str
    price: Decimal
    stock: int | None
    currency: str
    offers: tuple[MarketOfferFacts, ...]
    supplier: SupplierFacts
