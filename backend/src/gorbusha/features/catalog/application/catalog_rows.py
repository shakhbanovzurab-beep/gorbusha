"""Rows and offers of the supplier's catalogue, priced with the account's markup."""

from collections.abc import Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

from gorbusha.features.catalog.application.catalog_facts import (
    BestOfferFacts,
    CatalogRowFacts,
    OfferFacts,
)
from gorbusha.features.catalog.domain.markup import (
    MarkupOverride,
    MarkupRule,
    price_with_markup,
    resolve_markup,
)
from gorbusha.features.catalog.domain.places import PlaceKind, stored_place_key
from gorbusha.features.catalog.infrastructure.records import ProductOffer

HUNDRED = Decimal("100")
CENTS = Decimal("0.01")


def row_facts(
    row: Sequence[Any],
    rules: tuple[MarkupRule, ...],
    overrides: Mapping[UUID, MarkupOverride],
) -> CatalogRowFacts:
    product, listing, vendor_name, best, offers, overlaps = (
        row[0],
        row[1],
        row[2],
        row[3],
        row[4],
        row[5],
    )
    markup = resolve_markup(
        product.key, product.category, best.vendor_id, rules, overrides.get(product.id)
    )
    sale = price_with_markup(best.price, markup)
    margin = sale - best.price
    return CatalogRowFacts(
        key=product.key,
        name=product.name,
        brand=product.brand,
        storage=product.storage,
        color=product.color,
        category=product.category,
        preferred_price_list_id=product.preferred_price_list_id,
        preferred_place=product.preferred_place,
        country_preferences=dict(product.country_preferences),
        offers_count=offers,
        overlap_vendors=overlaps,
        best_offer=_best(best, vendor_name),
        purchase=best.price,
        sale=sale,
        margin=margin,
        margin_percent=percent_of(margin, best.price),
        markup_kind=markup.kind.value,
        markup_value=markup.value,
        markup_source=None if markup.source is None else markup.source.value,
        stock=listing.stock,
        updated_at=listing.updated_at,
    )


def _best(row: ProductOffer, vendor: str) -> BestOfferFacts:
    return BestOfferFacts(
        id=row.id,
        price_list_id=row.price_list_id,
        vendor_id=row.vendor_id,
        vendor=vendor,
        country=row.place_code if row.place_kind == PlaceKind.COUNTRY.value else None,
        category_emoji=row.place_emoji if row.place_kind == PlaceKind.CATEGORY.value else None,
        place_key=stored_place_key(row.place_kind, row.place_code, row.place_emoji),
        price=row.price,
        stock=row.stock,
        sku=row.sku,
        uploaded_at=row.uploaded_at,
    )


def offer_facts(
    row: ProductOffer,
    vendor: str,
    *,
    sale: Decimal | None = None,
    margin: Decimal | None = None,
    margin_percent: Decimal | None = None,
) -> OfferFacts:
    return OfferFacts(
        id=row.id,
        vendor_id=row.vendor_id,
        vendor=vendor,
        price=row.price,
        currency=row.currency,
        stock=row.stock,
        sku=row.sku,
        country=row.place_code if row.place_kind == PlaceKind.COUNTRY.value else None,
        category_emoji=row.place_emoji if row.place_kind == PlaceKind.CATEGORY.value else None,
        place_key=stored_place_key(row.place_kind, row.place_code, row.place_emoji),
        price_list_id=row.price_list_id,
        uploaded_at=row.uploaded_at,
        sale=sale,
        margin=margin,
        margin_percent=margin_percent,
    )


def percent_of(margin: Decimal, purchase: Decimal) -> Decimal:
    if purchase <= 0:
        return Decimal("0")
    return (margin / purchase * HUNDRED).quantize(CENTS, rounding=ROUND_HALF_UP)
