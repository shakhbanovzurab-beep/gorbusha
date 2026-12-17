"""The whole store market in one read for the bulk snapshot.

The safe view's two per-row counts are counted once here instead of once per row;
the chosen offers are loaded once and the totals and facets are folded from the rows.
"""

from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Any, cast
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy import Select, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.market_query import MARKET_OFFER
from gorbusha.features.catalog.application.market_reads import (
    MarketCategoryFacet,
    MarketFacets,
    MarketPageFacts,
    MarketRowFacts,
    MarketSupplierFacet,
    MarketTotals,
    SupplierFacts,
    _chosen_offers,
)

MARKET_BULK = sa.table(
    "market_catalog_bulk",
    sa.column("listing_id", sa.Uuid()),
    sa.column("catalog_product_id", sa.Uuid()),
    sa.column("product_key", sa.Text()),
    sa.column("name", sa.Text()),
    sa.column("brand", sa.Text()),
    sa.column("storage", sa.Text()),
    sa.column("category", sa.Text()),
    sa.column("sale_price", sa.Numeric(14, 2)),
    sa.column("stock", sa.Integer()),
    sa.column("currency", sa.Text()),
    sa.column("sku", sa.Text()),
    sa.column("updated_at", sa.DateTime(timezone=True)),
    sa.column("supplier_id", sa.Uuid()),
    sa.column("supplier_name", sa.Text()),
    sa.column("supplier_city", sa.Text()),
    sa.column("supplier_status", sa.Text()),
    sa.column("supplier_rating", sa.Numeric(2, 1)),
    sa.column("supplier_contact_name", sa.Text()),
    sa.column("supplier_phone", sa.Text()),
    sa.column("supplier_telegram_username", sa.Text()),
    sa.column("min_order", sa.Integer()),
    sa.column("country_preferences", sa.JSON()),
    sa.column("color", sa.Text()),
)

MARKET_COLUMNS = (
    MARKET_BULK.c.listing_id,
    MARKET_BULK.c.catalog_product_id,
    MARKET_BULK.c.product_key,
    MARKET_BULK.c.name,
    MARKET_BULK.c.brand,
    MARKET_BULK.c.storage,
    MARKET_BULK.c.category,
    MARKET_BULK.c.sale_price,
    MARKET_BULK.c.stock,
    MARKET_BULK.c.currency,
    MARKET_BULK.c.sku,
    MARKET_BULK.c.updated_at,
    MARKET_BULK.c.supplier_id,
    MARKET_BULK.c.supplier_name,
    MARKET_BULK.c.supplier_city,
    MARKET_BULK.c.supplier_status,
    MARKET_BULK.c.supplier_rating,
    MARKET_BULK.c.supplier_contact_name,
    MARKET_BULK.c.supplier_phone,
    MARKET_BULK.c.supplier_telegram_username,
    MARKET_BULK.c.min_order,
    MARKET_BULK.c.country_preferences,
    MARKET_BULK.c.color,
)


@dataclass(frozen=True, slots=True)
class MarketSource:
    """A complete market read: the rows and the fingerprint of their state."""

    facts: MarketPageFacts
    fingerprint: str


def market_fingerprint_statement() -> Select[Any]:
    """A cheap identity of the market view: visible rows, last change and suppliers."""
    return cast(
        "Select[Any]",
        select(
            func.count(MARKET_BULK.c.listing_id),
            func.max(MARKET_BULK.c.updated_at),
            func.count(func.distinct(MARKET_BULK.c.supplier_id)),
        ),
    )


async def market_fingerprint(transactions: Transactions) -> str:
    """The current fingerprint of the market view."""
    async with transactions.begin(TenancyScope(), read_only=True, repeatable=True) as session:
        values = (await session.execute(market_fingerprint_statement())).one()
    return _fingerprint(values[0], values[1], values[2])


async def market_source(transactions: Transactions) -> MarketSource:
    """Every market row and its chosen offers with the fingerprint of one state."""
    async with transactions.begin(TenancyScope(), read_only=True, repeatable=True) as session:
        await session.execute(text("SET LOCAL enable_nestloop = off"))
        found = await _all_market_rows(session)
        items = await _with_offers(session, found)
        values = (await session.execute(market_fingerprint_statement())).one()
    return MarketSource(
        MarketPageFacts(
            items,
            None,
            _market_totals(items),
            _market_facets(items),
        ),
        _fingerprint(values[0], values[1], values[2]),
    )


async def _all_market_rows(session: AsyncSession) -> tuple[MarketRowFacts, ...]:
    """The full market view without its two per-row counts; they are counted once here."""
    statement = select(*MARKET_COLUMNS).order_by(MARKET_BULK.c.name, MARKET_BULK.c.listing_id)
    rows = tuple(_market_row(row) for row in (await session.execute(statement)).all())
    counted = (
        await session.execute(
            select(
                MARKET_OFFER.c.supplier_id,
                MARKET_OFFER.c.catalog_product_id,
                func.count(),
            ).group_by(MARKET_OFFER.c.supplier_id, MARKET_OFFER.c.catalog_product_id)
        )
    ).all()
    offers: dict[tuple[UUID, UUID], int] = {(row[0], row[1]): int(row[2]) for row in counted}
    by_key: dict[str, set[UUID]] = defaultdict(set)
    for row in rows:
        by_key[row.key].add(row.supplier.id)
    return tuple(
        replace(
            row,
            offers_count=offers.get((row.supplier.id, row.catalog_product_id), 0),
            supplier_count=len(by_key[row.key]),
        )
        for row in rows
    )


async def _with_offers(
    session: AsyncSession, items: Sequence[MarketRowFacts]
) -> tuple[MarketRowFacts, ...]:
    """Load the chosen offers from the base table with the market rows' suppliers."""
    if not items:
        return ()
    wanted = {(item.catalog_product_id, item.supplier.id) for item in items}
    products = {product_id for product_id, _supplier in wanted}
    suppliers = {supplier for _product_id, supplier in wanted}
    rows = (
        await session.execute(
            select(MARKET_OFFER)
            .where(
                MARKET_OFFER.c.catalog_product_id.in_(products),
                MARKET_OFFER.c.supplier_id.in_(suppliers),
            )
            .order_by(MARKET_OFFER.c.price, MARKET_OFFER.c.offer_id)
        )
    ).all()
    by_item: dict[tuple[UUID, UUID], list[Sequence[Any]]] = defaultdict(list)
    for offer_row in rows:
        key = (offer_row[2], offer_row[1])
        if key in wanted:
            by_item[key].append(offer_row)
    return tuple(
        replace(
            item,
            offers=_chosen_offers(
                item, by_item.get((item.catalog_product_id, item.supplier.id), ())
            ),
        )
        for item in items
    )


def _market_row(row: Sequence[Any]) -> MarketRowFacts:
    """One market view row in the facts shape the page endpoints use."""
    return MarketRowFacts(
        listing_id=row[0],
        catalog_product_id=row[1],
        key=row[2],
        name=row[3],
        brand=row[4],
        storage=row[5],
        category=row[6],
        price=row[7],
        stock=row[8],
        currency=row[9],
        sku=row[10],
        updated_at=row[11],
        supplier=SupplierFacts(
            id=row[12],
            name=row[13],
            city=row[14] or "",
            status=row[15],
            rating=row[16],
            min_order=row[20],
        ),
        offers_count=0,
        supplier_count=0,
        country_preferences=dict(row[21] or {}),
        color=row[22],
    )


def _market_totals(items: Sequence[MarketRowFacts]) -> MarketTotals:
    prices = [item.price for item in items]
    return MarketTotals(
        products=len(items),
        suppliers=len({item.supplier.id for item in items}),
        min_price=min(prices) if prices else None,
        max_price=max(prices) if prices else None,
    )


def _market_facets(items: Sequence[MarketRowFacts]) -> MarketFacets:
    categories = Counter(item.category for item in items)
    suppliers = Counter((item.supplier.id, item.supplier.name) for item in items)
    prices = [item.price for item in items]
    return MarketFacets(
        categories=tuple(
            MarketCategoryFacet(value, count)
            for value, count in sorted(categories.items(), key=lambda item: (-item[1], item[0]))
        ),
        suppliers=tuple(
            MarketSupplierFacet(value, label, count)
            for (value, label), count in sorted(suppliers.items(), key=lambda item: item[0][1])
        ),
        min_price=min(prices) if prices else None,
        max_price=max(prices) if prices else None,
    )


def _fingerprint(rows: object, changed: object, scope: object) -> str:
    """One string that changes whenever the visible market state changes."""
    moment = changed.isoformat() if isinstance(changed, datetime) else "-"
    return f"{rows}:{moment}:{scope}"
