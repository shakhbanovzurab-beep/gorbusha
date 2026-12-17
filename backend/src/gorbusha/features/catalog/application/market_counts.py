"""Filtered market totals and facets, cached briefly under their filter fingerprint."""

import hashlib
import json
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from typing import Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.cache.port import Cache, CacheKey
from gorbusha.features.catalog.application.market_facts import (
    MarketCategoryFacet,
    MarketFacets,
    MarketSupplierFacet,
    MarketTotals,
)
from gorbusha.features.catalog.application.market_query import MARKET, MarketFilters, filters_of

NAMESPACE: Final = "catalog.market_counts.v1"
KEPT_FOR: Final = timedelta(seconds=5)


class _CountsCache(BaseModel):
    """The serialized form of one market filter's counts."""

    model_config = ConfigDict(frozen=True)

    products: int
    suppliers_count: int
    min_price: str | None
    max_price: str | None
    categories: list[tuple[str, int]]
    suppliers: list[tuple[str, str, int]]


async def counts_of(
    session: AsyncSession, filters: MarketFilters
) -> tuple[MarketTotals, MarketFacets]:
    """The three filter aggregates, in the caller's read transaction."""
    where = filters_of(filters)
    total = (
        await session.execute(
            select(
                func.count(),
                func.count(func.distinct(MARKET.c.supplier_id)),
                func.min(MARKET.c.sale_price),
                func.max(MARKET.c.sale_price),
            ).where(*where)
        )
    ).one()
    categories = [
        MarketCategoryFacet(row[0], int(row[1]))
        for row in await session.execute(
            select(MARKET.c.category, func.count())
            .where(*where)
            .group_by(MARKET.c.category)
            .order_by(func.count().desc(), MARKET.c.category)
        )
    ]
    suppliers = [
        MarketSupplierFacet(row[0], row[1], int(row[2]))
        for row in await session.execute(
            select(MARKET.c.supplier_id, MARKET.c.supplier_name, func.count())
            .where(*where)
            .group_by(MARKET.c.supplier_id, MARKET.c.supplier_name)
            .order_by(MARKET.c.supplier_name)
        )
    ]
    totals = MarketTotals(int(total[0]), int(total[1]), total[2], total[3])
    facets = MarketFacets(tuple(categories), tuple(suppliers), total[2], total[3])
    return totals, facets


def counts_key(filters: MarketFilters) -> CacheKey:
    """One cache entry per normalized filter set."""
    payload = {
        "query": (filters.query or "").strip().casefold(),
        "suppliers": sorted(str(item) for item in filters.suppliers),
        "categories": sorted(filters.categories),
        "stock": filters.stock.value,
        "min_price": None if filters.min_price is None else str(filters.min_price),
        "max_price": None if filters.max_price is None else str(filters.max_price),
    }
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return CacheKey(NAMESPACE, digest[:48])


async def cached(
    cache: Cache | None, filters: MarketFilters
) -> tuple[MarketTotals, MarketFacets] | None:
    """The cached aggregates, when they are there and well-formed."""
    if cache is None:
        return None
    raw = await cache.get(counts_key(filters))
    if raw is None:
        return None
    try:
        return _decode(raw)
    except ValidationError, TypeError, ValueError, InvalidOperation:
        return None


async def store(
    cache: Cache | None,
    filters: MarketFilters,
    totals: MarketTotals,
    facets: MarketFacets,
) -> None:
    """Publish the computed aggregates after the read transaction has committed."""
    if cache is None:
        return
    await cache.set(counts_key(filters), _encode(totals, facets), KEPT_FOR)


def _encode(totals: MarketTotals, facets: MarketFacets) -> bytes:
    model = _CountsCache(
        products=totals.products,
        suppliers_count=totals.suppliers,
        min_price=None if totals.min_price is None else str(totals.min_price),
        max_price=None if totals.max_price is None else str(totals.max_price),
        categories=[(item.value, item.count) for item in facets.categories],
        suppliers=[(str(item.value), item.label, item.count) for item in facets.suppliers],
    )
    return model.model_dump_json().encode()


def _decode(raw: bytes) -> tuple[MarketTotals, MarketFacets]:
    model = _CountsCache.model_validate_json(raw)
    low = None if model.min_price is None else Decimal(model.min_price)
    high = None if model.max_price is None else Decimal(model.max_price)
    totals = MarketTotals(model.products, model.suppliers_count, low, high)
    facets = MarketFacets(
        tuple(MarketCategoryFacet(value, count) for value, count in model.categories),
        tuple(
            MarketSupplierFacet(UUID(value), label, count)
            for value, label, count in model.suppliers
        ),
        low,
        high,
    )
    return totals, facets
