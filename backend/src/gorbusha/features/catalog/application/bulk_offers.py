"""Every offer of the supplier's catalogue for the bulk snapshot, grouped by product.

The cabinet lists a line per offer, so the snapshot carries them all. They are read in one
statement as plain columns: thousands of mapped objects cost more than the query.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any, cast
from uuid import UUID

from sqlalchemy import Select, select

from gorbusha.features.catalog.application.catalog_facts import BestOfferFacts
from gorbusha.features.catalog.domain.places import PlaceKind, stored_place_key
from gorbusha.features.catalog.infrastructure.records import ProductOffer


def supplier_offers_statement(org_id: UUID) -> Select[Any]:
    """The account's offers, cheapest first within a product."""
    return cast(
        "Select[Any]",
        select(
            ProductOffer.product_id,
            ProductOffer.id,
            ProductOffer.price_list_id,
            ProductOffer.vendor_id,
            ProductOffer.place_kind,
            ProductOffer.place_code,
            ProductOffer.place_emoji,
            ProductOffer.price,
            ProductOffer.stock,
            ProductOffer.sku,
            ProductOffer.uploaded_at,
        )
        .where(ProductOffer.org_id == org_id)
        .order_by(ProductOffer.product_id, ProductOffer.price, ProductOffer.id),
    )


def offers_by_product(
    rows: Sequence[Sequence[Any]], vendors: Mapping[UUID, str]
) -> dict[UUID, tuple[BestOfferFacts, ...]]:
    """The offers of every product in the order they were read."""
    found: dict[UUID, list[BestOfferFacts]] = defaultdict(list)
    for product_id, offer_id, list_id, vendor_id, kind, code, emoji, *rest in rows:
        price, stock, sku, uploaded_at = rest
        found[product_id].append(
            BestOfferFacts(
                id=offer_id,
                price_list_id=list_id,
                vendor_id=vendor_id,
                vendor=vendors.get(vendor_id, ""),
                country=code if kind == PlaceKind.COUNTRY.value else None,
                category_emoji=emoji if kind == PlaceKind.CATEGORY.value else None,
                place_key=stored_place_key(kind, code, emoji),
                price=price,
                stock=stock,
                sku=sku,
                uploaded_at=uploaded_at,
            )
        )
    return {product_id: tuple(offers) for product_id, offers in found.items()}


def overlap_of(offers: Sequence[BestOfferFacts]) -> int:
    """The most vendors that offer the product in one and the same place."""
    places: dict[str, set[UUID]] = defaultdict(set)
    for offer in offers:
        places[offer.place_key].add(offer.vendor_id)
    return max((len(vendors) for vendors in places.values()), default=0)
