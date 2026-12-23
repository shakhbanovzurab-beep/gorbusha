"""The whole store market in one read for the bulk snapshot.

The safe view's two per-row counts are counted once here instead of once per row;
the chosen offers are loaded once and the totals and facets are folded from the rows.
"""

import asyncio
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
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
from gorbusha.features.catalog.application.snapshot_state import (
    change_total,
    read_in_batches,
    state_fingerprint,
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
    """A cheap identity of the market view: what every supplier shows of itself and its rows."""
    supplier = (
        MARKET_BULK.c.supplier_id,
        MARKET_BULK.c.supplier_name,
        MARKET_BULK.c.supplier_city,
        MARKET_BULK.c.supplier_status,
        MARKET_BULK.c.supplier_rating,
        MARKET_BULK.c.min_order,
    )
    return cast(
        "Select[Any]",
        select(
            *supplier,
            func.count(MARKET_BULK.c.listing_id),
            func.max(MARKET_BULK.c.updated_at),
            change_total(MARKET_BULK.c.updated_at),
        )
        .group_by(*supplier)
        .order_by(MARKET_BULK.c.supplier_id),
    )


async def market_fingerprint(transactions: Transactions) -> str:
    """The current fingerprint of the market view."""
    async with transactions.begin(TenancyScope(), read_only=True, repeatable=True) as session:
        return await _market_state(session)


async def _market_state(session: AsyncSession) -> str:
    return state_fingerprint((await session.execute(market_fingerprint_statement())).all())


async def market_source(transactions: Transactions) -> MarketSource:
    """Every market row and its chosen offers with the fingerprint of one state."""
    async with transactions.begin(TenancyScope(), read_only=True, repeatable=True) as session:
        await session.execute(text("SET LOCAL enable_nestloop = off"))
        rows = await read_in_batches(
            session,
            select(*MARKET_COLUMNS).order_by(MARKET_BULK.c.name, MARKET_BULK.c.listing_id),
        )
        offers = await read_in_batches(
            session, select(MARKET_OFFER).order_by(MARKET_OFFER.c.price, MARKET_OFFER.c.offer_id)
        )
        fingerprint = await _market_state(session)
    # Соединение уже отдано, а сборка тысяч строк не занимает event loop.
    return MarketSource(await asyncio.to_thread(_market_facts, rows, offers), fingerprint)


def _market_facts(
    rows: Sequence[Sequence[Any]], offers: Sequence[Sequence[Any]]
) -> MarketPageFacts:
    """The market's rows with their offers and the counts the page view takes per row."""
    by_product: dict[tuple[UUID, UUID], list[Sequence[Any]]] = defaultdict(list)
    for offer in offers:
        by_product[offer[2], offer[1]].append(offer)
    found = [_market_row(row) for row in rows]
    suppliers: dict[str, set[UUID]] = defaultdict(set)
    for item in found:
        suppliers[item.key].add(item.supplier.id)
    items = tuple(
        replace(
            item,
            offers_count=len(by_product.get((item.catalog_product_id, item.supplier.id), ())),
            supplier_count=len(suppliers[item.key]),
            offers=_chosen_offers(
                item, by_product.get((item.catalog_product_id, item.supplier.id), ())
            ),
        )
        for item in found
    )
    return MarketPageFacts(items, None, _market_totals(items), _market_facets(items))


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
