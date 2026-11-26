"""The best offer and the market listing of one product (G1).

A supplier's offers from every price list merge into one product. The best purchase is the
cheapest offer overall: a pre-order or an out-of-stock line is still a source you can order
from, and hiding it behind a dearer in-stock offer loses the cheapest price. Availability
stays beside the price as the total stock across the offers. The listing's sale price comes
from the resolved markup and is a whole rouble.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from gorbusha.features.catalog.domain.markup import (
    MarkupOverride,
    MarkupRule,
    price_with_markup,
    resolve_markup,
)
from gorbusha.features.catalog.domain.places import OfferPlace, offer_place_key


@dataclass(frozen=True, slots=True)
class Offer:
    """One price of a product from one vendor's price list."""

    id: UUID
    product_id: UUID
    vendor_id: UUID
    price_list_id: UUID
    price: Decimal
    stock: int | None
    sku: str | None
    place: OfferPlace | None
    uploaded_at: datetime


@dataclass(frozen=True, slots=True)
class Listing:
    """The account's market row: the best purchase, the sale price and the stock."""

    product_id: UUID
    best_offer_id: UUID
    purchase_price: Decimal
    sale_price: Decimal
    stock: int | None
    sku: str | None
    category: str
    currency: str
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class ListingTerms:
    """What turns a purchase price into a sale price: the rules, the override and currency."""

    rules: tuple[MarkupRule, ...] = ()
    override: MarkupOverride | None = None
    currency: str = "RUB"
    # The price list and place of the offer shown; none means the cheapest offer.
    preferred_price_list_id: UUID | None = None
    preferred_place: str | None = None


DEFAULT_TERMS = ListingTerms()


def preferred_offer(
    offers: tuple[Offer, ...], price_list_id: UUID | None, place: str | None
) -> Offer | None:
    """The offer of the chosen list and place; none when the list no longer has it."""
    if price_list_id is None:
        return None
    chosen = tuple(
        offer
        for offer in offers
        if offer.price_list_id == price_list_id
        and offer_place_key(offer.place) == (place or "none")
    )
    return best_offer(chosen)


def best_offer(offers: tuple[Offer, ...]) -> Offer | None:
    """The cheapest offer; an in-stock offer wins a tie; None for no offers."""
    if not offers:
        return None
    return min(
        offers,
        key=lambda offer: (
            offer.price,
            0 if offer.stock is None or offer.stock > 0 else 1,
            offer.uploaded_at,
        ),
    )


def build_listing(
    product_id: UUID,
    category: str,
    offers: tuple[Offer, ...],
    terms: ListingTerms = DEFAULT_TERMS,
) -> Listing | None:
    """The listing of a product, or None when it has no offers."""
    best = (
        preferred_offer(offers, terms.preferred_price_list_id, terms.preferred_place)
        or best_offer(offers)
    )
    if best is None:
        return None
    key = str(product_id)
    markup = resolve_markup(key, category, best.vendor_id, terms.rules, terms.override)
    return Listing(
        product_id=product_id,
        best_offer_id=best.id,
        purchase_price=best.price,
        sale_price=price_with_markup(best.price, markup),
        stock=_stock_of(offers),
        sku=best.sku,
        category=category,
        currency=terms.currency,
        updated_at=max(offer.uploaded_at for offer in offers),
    )


def _stock_of(offers: tuple[Offer, ...]) -> int | None:
    """How many units the suppliers have together; None when no offer names a stock."""
    known = [offer.stock for offer in offers if offer.stock is not None]
    return sum(known) if known else None
