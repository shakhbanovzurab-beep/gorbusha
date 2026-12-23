"""One product of the supplier's catalogue with its offers, as the API answers it."""

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.features.catalog.application.catalog_facts import CatalogDetailFacts, OfferFacts
from gorbusha.features.catalog.channels.http.catalog_rows import MarkupOut, markup_out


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
