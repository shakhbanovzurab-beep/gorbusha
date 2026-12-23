"""One listing by country: what each costs, how many units are left, whose offers give them.

A listing joins a supplier's offers of a product from every country. An order may name the
country; then its price, its reservation and its delivery belong to the offers of that country.
The offer that speaks for a country is the catalogue's own choice (`market_reads`) and the
showcase's (the view `market_supply`): the price list the supplier set for the country, then
stock, price and id.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.catalog.application.listing_rebuild import among
from gorbusha.features.catalog.contracts.market import CountryLines, CountryQuote
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.catalog.infrastructure.records import CatalogProduct, ProductOffer


@dataclass(frozen=True, slots=True)
class _Offer:
    """The part of an offer that decides its country's price and stock."""

    id: UUID
    price_list_id: UUID
    price: Decimal
    sale_price: Decimal
    stock: int | None
    sku: str | None


async def country_quotes(
    session: AsyncSession, supplier_org_id: UUID, listings: Sequence[MarketListing]
) -> dict[UUID, dict[str, CountryQuote]]:
    """Every country of these listings by product; an empty code is offers without a country."""
    products = {row.product_id for row in listings}
    if not products:
        return {}
    rows = await session.execute(
        select(
            ProductOffer.product_id,
            ProductOffer.place_code,
            ProductOffer.id,
            ProductOffer.price_list_id,
            ProductOffer.price,
            ProductOffer.sale_price,
            ProductOffer.stock,
            ProductOffer.sku,
        ).where(ProductOffer.org_id == supplier_org_id, among(ProductOffer.product_id, products))
    )
    offers: dict[UUID, dict[str, list[_Offer]]] = {}
    for row in rows:
        offer = _Offer(row.id, row.price_list_id, row.price, row.sale_price, row.stock, row.sku)
        offers.setdefault(row.product_id, {}).setdefault(row.place_code or "", []).append(offer)
    preferences = {
        product_id: chosen
        for product_id, chosen in await session.execute(
            select(CatalogProduct.id, CatalogProduct.country_preferences).where(
                CatalogProduct.org_id == supplier_org_id, among(CatalogProduct.id, products)
            )
        )
    }
    return {
        row.product_id: _quotes(
            row, offers.get(row.product_id, {}), preferences.get(row.product_id) or {}
        )
        for row in listings
    }


def _quotes(
    listing: MarketListing,
    offers: Mapping[str, Sequence[_Offer]],
    preferences: Mapping[str, str | None],
) -> dict[str, CountryQuote]:
    quotes: dict[str, CountryQuote] = {}
    for country, own in offers.items():
        chosen = _chosen(own, preferences.get(country))
        known = [offer.stock for offer in own if offer.stock is not None]
        is_best = any(offer.id == listing.best_offer_id for offer in own)
        quotes[country] = CountryQuote(
            price=chosen.sale_price,
            purchase_price=chosen.price,
            sku=chosen.sku,
            available=_left(listing, country, sum(known), is_best=is_best),
        )
    return quotes


def _chosen(offers: Sequence[_Offer], price_list_id: str | None) -> _Offer:
    preferred = [offer for offer in offers if str(offer.price_list_id) == price_list_id]
    return min(
        preferred or offers,
        key=lambda offer: ((offer.stock or 0) <= 0, offer.sale_price, offer.id),
    )


def _left(listing: MarketListing, country: str, stock: int, *, is_best: bool) -> int | None:
    """The units of one country no order holds; None while the listing names no stock at all."""
    if listing.stock is None:
        return None
    named = listing.reserved_countries
    held = named.get(country, 0)
    if is_best:
        # Заказ без страны берёт цену лучшего предложения — его страна и держит резерв.
        held += max(0, listing.reserved_stock - sum(named.values()))
    return max(0, min(listing.stock - listing.reserved_stock, stock - held))


def moved(held: Mapping[str, int], units: Mapping[str, int], sign: int) -> dict[str, int]:
    """The units held by country after an order takes (1) or leaves (-1) them."""
    after = dict(held)
    for country, quantity in units.items():
        after[country] = after.get(country, 0) + sign * quantity
    return {country: quantity for country, quantity in after.items() if quantity > 0}


async def take_from_offers(
    session: AsyncSession,
    supplier_org_id: UUID,
    lines: Mapping[UUID, int],
    countries: CountryLines,
    best: Collection[UUID],
) -> dict[UUID, int]:
    """Take delivered units from the offers and say how many the listing loses.

    Units ordered from a country leave that country's offers; the rest leave the offer on sale
    first, then the cheapest. A country that no longer has the units gives what it has: the
    other countries' units were not delivered and stay on sale.
    """
    offers = sorted(
        await session.scalars(
            select(ProductOffer)
            .where(
                ProductOffer.org_id == supplier_org_id,
                among(ProductOffer.product_id, set(lines)),
                ProductOffer.stock > 0,
            )
            .order_by(ProductOffer.product_id, ProductOffer.price, ProductOffer.id)
            .with_for_update()
        ),
        key=lambda offer: offer.id not in best,
    )
    named = {
        (product_id, country): quantity
        for product_id, units in countries.items()
        for country, quantity in units.items()
    }
    left = {
        product_id: quantity - sum(countries.get(product_id, {}).values())
        for product_id, quantity in lines.items()
    }
    for offer in offers:
        place = (offer.product_id, offer.place_code or "")
        named[place] = named.get(place, 0) - _take(offer, named.get(place, 0))
    for offer in offers:
        left[offer.product_id] -= _take(offer, left[offer.product_id])
    gone = dict(lines)
    for (product_id, _), missing in named.items():
        gone[product_id] = gone.get(product_id, 0) - missing
    return gone


def _take(offer: ProductOffer, wanted: int) -> int:
    taken = min(wanted, offer.stock or 0)
    offer.stock = (offer.stock or 0) - taken
    return taken
