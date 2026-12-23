"""The market's orderable listings for a store's purchase (`MARKET_OFFERS`, ADR 0098 LO-D7).

The market view finds the rows by words, as a store sees them; each supplier's listings are
then read in that supplier's scope for what an order takes now — the sale price, the stock
less what orders already hold, and the country of the offer the price comes from — so a plan
prices and counts exactly what `orders` will quote when it sends the order.
"""

from collections.abc import Sequence
from decimal import Decimal
from typing import Any, Final
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.search import term_condition
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.search import search_terms
from gorbusha.features.catalog.application.market_query import MARKET
from gorbusha.features.catalog.contracts.market_offers import MarketOffer
from gorbusha.features.catalog.domain.sameness import color_of, sameness_key
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.catalog.infrastructure.records import ProductOffer

WORDS_MAX: Final = 12
COUNTRY: Final = "country"


class MarketOfferSearch:
    """Finds the listings a store may order, priced and counted as an order quotes them."""

    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    async def find(self, query: str, limit: int) -> tuple[MarketOffer, ...]:
        """The listings holding every word of the query in their brand, name or SKU, cheapest
        first."""
        terms = search_terms(query)[:WORDS_MAX]
        if not terms:
            return ()
        statement = (
            select(
                MARKET.c.supplier_id, MARKET.c.supplier_name, MARKET.c.min_order,
                MARKET.c.catalog_product_id, MARKET.c.name, MARKET.c.brand, MARKET.c.storage,
                MARKET.c.color,
            )
            .where(
                *(
                    sa.or_(
                        term_condition(MARKET.c.brand, term),
                        term_condition(MARKET.c.category, term),
                        term_condition(MARKET.c.name, term),
                        term_condition(MARKET.c.sku, term),
                    )
                    for term in terms
                )
            )
            .order_by(MARKET.c.sale_price, MARKET.c.listing_id)
            .limit(limit)
        )  # fmt: skip
        async with self._transactions.begin(TenancyScope(), read_only=True) as session:
            rows = list((await session.execute(statement)).all())
        by_supplier: dict[UUID, list[Sequence[Any]]] = {}
        for row in rows:
            by_supplier.setdefault(row[0], []).append(row)
        found: list[MarketOffer] = []
        for supplier_id, supplier_rows in by_supplier.items():
            found.extend(await self._orderable(supplier_id, supplier_rows))
        found.sort(key=lambda offer: (offer.price, offer.supplier_name, str(offer.product_id)))
        return tuple(found)

    async def _orderable(
        self, supplier_id: UUID, rows: Sequence[Sequence[Any]]
    ) -> list[MarketOffer]:
        """The supplier's listings of these rows as an order quotes them, in its own scope."""
        products = {row[3] for row in rows}
        scope = TenancyScope(org_id=supplier_id)
        async with self._transactions.begin(scope, read_only=True) as session:
            listings = {
                listing.product_id: listing
                for listing in await session.scalars(
                    select(MarketListing).where(
                        MarketListing.org_id == supplier_id, MarketListing.product_id.in_(products)
                    )
                )
            }
            places = await _countries(session, supplier_id, products)
        offers = []
        for row in rows:
            listing = listings.get(row[3])
            if listing is None:
                continue
            available = (
                None if listing.stock is None else max(0, listing.stock - listing.reserved_stock)
            )
            offers.append(
                MarketOffer(
                    supplier_id=supplier_id, supplier_name=row[1], min_order=int(row[2] or 0),
                    product_id=row[3], name=row[4], brand=row[5], storage=row[6],
                    color=color_of(row[4], row[7]) or None,
                    sameness=sameness_key(row[5], row[4], row[6], row[7]),
                    country=places.get((row[3], listing.best_offer_id)),
                    countries=tuple(sorted({c for (p, _), c in places.items() if p == row[3]})),
                    price=Decimal(listing.sale_price), available=available,
                    currency=listing.currency,
                )
            )  # fmt: skip
        return offers


async def _countries(
    session: AsyncSession, supplier_id: UUID, products: set[UUID]
) -> dict[tuple[UUID, UUID], str]:
    """The country of each offer of these products that comes from one: (product, offer)."""
    rows = await session.execute(
        select(ProductOffer.product_id, ProductOffer.id, ProductOffer.place_code).where(
            ProductOffer.org_id == supplier_id,
            ProductOffer.product_id.in_(products),
            ProductOffer.place_kind == COUNTRY,
        )
    )
    return {(row[0], row[1]): str(row[2]).upper() for row in rows}
