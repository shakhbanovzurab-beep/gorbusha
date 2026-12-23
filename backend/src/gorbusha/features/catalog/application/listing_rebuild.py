"""Market listings rebuilt from their offers and markup, one writer per supplier at a time.

A listing is derived: its prices come from the best offer and the markup, its stock from the
sum of the offers. Everything that changes offers or markup rebuilds the listings of the
touched products in its own transaction, and first takes the supplier's catalogue lock:
without it a rebuild that read the offers before an import committed would write the old
price over the new one.

`reserved_stock` is not derived — it counts what sent orders hold — so a rebuild never
touches it, and a product that leaves every price list keeps its listing, out of stock,
until its orders are delivered or cancelled. Deleting the row would forget the reservation,
and the product's return with the next price list would sell the held units twice.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Final
from uuid import UUID

from sqlalchemy import ColumnElement, Uuid, any_, delete, func, literal, select, update
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.ids import new_id
from gorbusha.features.catalog.application.account_markup import account_markup
from gorbusha.features.catalog.contracts.events import PriceChanged
from gorbusha.features.catalog.domain.listings import ListingTerms, Offer, build_listing
from gorbusha.features.catalog.domain.markup import (
    MarkupOverride,
    MarkupRule,
    price_with_markup,
    resolve_markup,
)
from gorbusha.features.catalog.domain.places import OfferPlace, PlaceCategory, PlaceKind
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.catalog.infrastructure.records import CatalogProduct, ProductOffer

# Оператор PostgreSQL принимает не больше 65 535 параметров, а у строки листинга их 13.
WRITE_BATCH: Final = 1000
REBUILT: Final = (
    "best_offer_id", "name", "brand", "purchase_price", "sale_price", "stock", "sku",
    "category", "currency", "updated_at",
)  # fmt: skip


@dataclass(frozen=True, slots=True)
class ListingInput:
    """What one recompute reads: the offers, products, markup and time."""

    org_id: UUID
    product_ids: Collection[UUID]
    grouped: Mapping[UUID, list[ProductOffer]]
    products: Mapping[UUID, CatalogProduct]
    rules: tuple[MarkupRule, ...]
    overrides: Mapping[UUID, MarkupOverride]
    now: datetime


async def lock_catalogue(session: AsyncSession, org_id: UUID) -> None:
    """Make this transaction the only writer of the supplier's offers and listings.

    Taken before the first change of an offer: a transaction that locked an offer's row and
    then waited here would deadlock with an import that holds the lock and wants the row.
    A repeat inside one transaction costs a round trip and changes nothing.
    """
    await session.execute(select(func.pg_advisory_xact_lock(func.hashtext(str(org_id)))))


def among(column: InstrumentedAttribute[UUID], ids: Collection[UUID]) -> ColumnElement[bool]:
    """`column = ANY(ids)`: one array parameter, where `IN` would take one per id."""
    return column == any_(literal(list(ids), ARRAY(Uuid)))


async def drop_orphan_products(session: AsyncSession, org_id: UUID, product_ids: set[UUID]) -> None:
    """Delete the products that no offer mentions and no sent order holds."""
    if not product_ids:
        return
    offered = select(ProductOffer.product_id).where(
        ProductOffer.org_id == org_id, among(ProductOffer.product_id, product_ids)
    )
    held = select(MarketListing.product_id).where(
        MarketListing.org_id == org_id,
        among(MarketListing.product_id, product_ids),
        MarketListing.reserved_stock > 0,
    )
    await session.execute(
        delete(CatalogProduct).where(
            CatalogProduct.org_id == org_id,
            among(CatalogProduct.id, product_ids),
            CatalogProduct.id.not_in(offered),
            CatalogProduct.id.not_in(held),
        )
    )


async def recompute_listings(
    session: AsyncSession,
    org_id: UUID,
    product_ids: set[UUID],
    outbox: EventOutbox,
    now: datetime | None = None,
) -> None:
    """Rebuild the listings of these products and announce every price that moved."""
    if not product_ids:
        return
    await lock_catalogue(session, org_id)
    offers = list(
        await session.scalars(
            select(ProductOffer).where(
                ProductOffer.org_id == org_id, among(ProductOffer.product_id, product_ids)
            )
        )
    )
    products = {
        product.id: product
        for product in await session.scalars(
            select(CatalogProduct).where(
                CatalogProduct.org_id == org_id, among(CatalogProduct.id, product_ids)
            )
        )
    }
    rules, overrides = await account_markup(session, org_id)
    for offer in offers:
        product = products.get(offer.product_id)
        if product is None:
            continue
        offer.sale_price = price_with_markup(
            offer.price,
            resolve_markup(
                product.key, product.category, offer.vendor_id, rules, overrides.get(product.id)
            ),
        )
    grouped: dict[UUID, list[ProductOffer]] = {}
    for offer in offers:
        grouped.setdefault(offer.product_id, []).append(offer)
    existing = {
        row.product_id: row
        for row in await session.scalars(
            select(MarketListing).where(
                MarketListing.org_id == org_id, among(MarketListing.product_id, product_ids)
            )
        )
    }
    moment = now or datetime.now(UTC)
    # Порядок товаров — порядок захвата строк листинга: тот же, что у резерва и списания.
    ordered = sorted(product_ids)
    listings, without = _listing_rows(
        ListingInput(org_id, ordered, grouped, products, rules, overrides, moment)
    )
    await _write_listings(session, listings)
    await withdraw_listings(session, org_id, without, moment)
    await outbox.add_all(session, _price_changes(org_id, listings, existing))


def _price_changes(
    org_id: UUID, listings: Sequence[dict[str, Any]], existing: Mapping[UUID, MarketListing]
) -> list[PriceChanged]:
    """One event per listing whose purchase or sale price moved; a new listing has none."""
    events: list[PriceChanged] = []
    for values in listings:
        old = existing.get(values["product_id"])
        if old is None or (old.purchase_price, old.sale_price) == (
            values["purchase_price"],
            values["sale_price"],
        ):
            continue
        events.append(
            PriceChanged(
                org_id=org_id,
                product_id=values["product_id"],
                old_purchase=old.purchase_price,
                old_sale=old.sale_price,
                new_purchase=values["purchase_price"],
                new_sale=values["sale_price"],
            )
        )
    return events


def _listing_rows(data: ListingInput) -> tuple[list[dict[str, Any]], list[UUID]]:
    listings: list[dict[str, Any]] = []
    without: list[UUID] = []
    for product_id in data.product_ids:
        rows = data.grouped.get(product_id, [])
        product = data.products.get(product_id)
        listing = (
            None
            if product is None
            else build_listing(
                product_id,
                product.category,
                tuple(_offer(item) for item in rows),
                ListingTerms(
                    rules=data.rules,
                    override=data.overrides.get(product_id),
                    currency="RUB",
                    preferred_price_list_id=product.preferred_price_list_id,
                    preferred_place=product.preferred_place,
                ),
            )
        )
        if product is None or listing is None:
            without.append(product_id)
            continue
        listings.append(
            {
                "id": new_id(),
                "org_id": data.org_id,
                "product_id": product_id,
                "best_offer_id": listing.best_offer_id,
                "name": product.name,
                "brand": product.brand,
                "purchase_price": listing.purchase_price,
                "sale_price": listing.sale_price,
                "stock": listing.stock,
                "sku": listing.sku,
                "category": listing.category,
                "currency": listing.currency,
                "updated_at": data.now,
            }
        )
    return listings, without


async def _write_listings(session: AsyncSession, listings: Sequence[dict[str, Any]]) -> None:
    for start in range(0, len(listings), WRITE_BATCH):
        statement = pg_insert(MarketListing).values(list(listings[start : start + WRITE_BATCH]))
        await session.execute(
            statement.on_conflict_do_update(
                index_elements=["org_id", "product_id"],
                set_={name: statement.excluded[name] for name in REBUILT},
            )
        )


async def withdraw_listings(
    session: AsyncSession, org_id: UUID, product_ids: Sequence[UUID], now: datetime
) -> None:
    """Take products without offers off the market; one a sent order holds stays, empty."""
    if not product_ids:
        return
    listed = (MarketListing.org_id == org_id, among(MarketListing.product_id, product_ids))
    await session.execute(delete(MarketListing).where(*listed, MarketListing.reserved_stock == 0))
    await session.execute(update(MarketListing).where(*listed).values(stock=0, updated_at=now))


def _offer(row: ProductOffer) -> Offer:
    place = None
    if row.place_kind == PlaceKind.COUNTRY.value and row.place_code:
        place = OfferPlace(PlaceKind.COUNTRY, code=row.place_code)
    elif row.place_kind == PlaceKind.CATEGORY.value and row.place_emoji:
        try:
            place = OfferPlace(
                PlaceKind.CATEGORY,
                category=PlaceCategory.OTHER,
                emoji=row.place_emoji,
            )
        except ValueError:
            place = None
    return Offer(
        id=row.id,
        product_id=row.product_id,
        vendor_id=row.vendor_id,
        price_list_id=row.price_list_id,
        price=row.price,
        stock=row.stock,
        sku=row.sku,
        place=place,
        uploaded_at=row.uploaded_at,
    )
