"""Reading the store market from its safe view (G1.5)."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal
from http import HTTPStatus
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.pagination.page import PageRequest, page_of
from gorbusha.features.catalog.application.market_query import (
    CODEC,
    MARKET,
    MARKET_OFFER,
    MarketFilters,
    filters_of,
    page_statement,
    position_of,
)


@dataclass(frozen=True, slots=True)
class SupplierFacts:
    """The supplier profile a store sees on a market row."""

    id: UUID
    name: str
    city: str
    rating: Decimal | None
    delivery_days: int | None
    min_order: int | None
    status: str


@dataclass(frozen=True, slots=True)
class MarketRowFacts:
    """One supplier's offer in the market."""

    listing_id: UUID
    catalog_product_id: UUID
    key: str
    name: str
    brand: str
    storage: str | None
    category: str
    price: Decimal
    stock: int | None
    currency: str
    sku: str | None
    supplier: SupplierFacts
    offers_count: int
    supplier_count: int
    updated_at: datetime
    offers: tuple[MarketOfferFacts, ...] = ()


@dataclass(frozen=True, slots=True)
class MarketSupplierFacts:
    """One supplier of the store's directory with its range and terms."""

    id: UUID
    name: str
    city: str
    status: str
    rating: Decimal | None
    delivery_days: int | None
    min_order: int | None
    products: int
    offers: int
    min_price: Decimal | None
    max_price: Decimal | None
    categories: tuple[str, ...]
    updated_at: datetime | None


@dataclass(frozen=True, slots=True)
class MarketOfferFacts:
    """One price of a supplier's product."""

    id: UUID
    price: Decimal
    stock: int | None
    sku: str | None
    country: str | None
    category_emoji: str | None
    uploaded_at: datetime


@dataclass(frozen=True, slots=True)
class MarketCategoryFacet:
    """A category and its market rows."""

    value: str
    count: int


@dataclass(frozen=True, slots=True)
class MarketSupplierFacet:
    """A supplier and its market rows."""

    value: UUID
    label: str
    count: int


@dataclass(frozen=True, slots=True)
class MarketTotals:
    """Counts and price bounds over the filtered market."""

    products: int
    suppliers: int
    min_price: Decimal | None
    max_price: Decimal | None


@dataclass(frozen=True, slots=True)
class MarketFacets:
    """The market's filter values."""

    categories: tuple[MarketCategoryFacet, ...]
    suppliers: tuple[MarketSupplierFacet, ...]
    min_price: Decimal | None
    max_price: Decimal | None


@dataclass(frozen=True, slots=True)
class MarketPageFacts:
    """One page of the market."""

    items: tuple[MarketRowFacts, ...]
    next_cursor: str | None
    totals: MarketTotals
    facets: MarketFacets


@dataclass(frozen=True, slots=True)
class MarketDetailFacts:
    """One supplier's product with its offers."""

    product_id: UUID
    key: str
    name: str
    brand: str
    storage: str | None
    category: str
    price: Decimal
    stock: int | None
    currency: str
    offers: tuple[MarketOfferFacts, ...]
    supplier: SupplierFacts


class MarketReads:
    """Reads the market view; the route checks that the caller is a store."""

    def __init__(self, transactions: HomeTransactions) -> None:
        self._transactions = transactions

    async def rows(
        self, home: Home, filters: MarketFilters, request: PageRequest
    ) -> MarketPageFacts:
        """One page of supplier offers, filtered and keyset-paged."""
        statement = select(MARKET).where(*filters_of(filters))
        async with self._transactions.begin(TenancyScope(home), read_only=True) as session:
            rows = (
                await session.execute(
                    page_statement(statement, filters.sort, request.cursor, request.limit)
                )
            ).all()
            page = page_of(
                rows,
                request,
                CODEC,
                _row,
                lambda row: position_of(filters.sort, row),
            )
            items = await _with_offers(session, page.items)
            totals, facets = await _counts(session, filters)
        return MarketPageFacts(items, page.next_cursor, totals, facets)

    async def facets(self, home: Home, filters: MarketFilters) -> MarketFacets:
        """The filter values and price bounds of the filtered market."""
        async with self._transactions.begin(TenancyScope(home), read_only=True) as session:
            _, facets = await _counts(session, filters)
        return facets

    async def suppliers(self, home: Home) -> tuple[MarketSupplierFacts, ...]:
        """The real supplier directory: every active supplier that has market rows."""
        async with self._transactions.begin(TenancyScope(home), read_only=True) as session:
            rows = await session.execute(
                select(
                    MARKET.c.supplier_id,
                    MARKET.c.supplier_name,
                    MARKET.c.supplier_city,
                    MARKET.c.supplier_status,
                    func.max(MARKET.c.supplier_rating),
                    func.max(MARKET.c.delivery_days),
                    func.max(MARKET.c.min_order),
                    func.count(),
                    func.coalesce(func.sum(MARKET.c.offers_count), 0),
                    func.min(MARKET.c.sale_price),
                    func.max(MARKET.c.sale_price),
                    func.array_agg(func.distinct(MARKET.c.category)),
                    func.max(MARKET.c.updated_at),
                )
                .group_by(
                    MARKET.c.supplier_id,
                    MARKET.c.supplier_name,
                    MARKET.c.supplier_city,
                    MARKET.c.supplier_status,
                )
                .order_by(MARKET.c.supplier_name)
            )
        return tuple(
            MarketSupplierFacts(
                id=row[0],
                name=row[1],
                city=row[2] or "",
                status=row[3],
                rating=row[4],
                delivery_days=row[5],
                min_order=row[6],
                products=int(row[7]),
                offers=int(row[8]),
                min_price=row[9],
                max_price=row[10],
                categories=tuple(sorted(row[11] or ())),
                updated_at=row[12],
            )
            for row in rows
        )

    async def detail(self, home: Home, listing_id: UUID) -> MarketDetailFacts:
        """One supplier's market product with its offers."""
        async with self._transactions.begin(TenancyScope(home), read_only=True) as session:
            row = (
                await session.execute(select(MARKET).where(MARKET.c.listing_id == listing_id))
            ).first()
            if row is None:
                raise AppError("market_product_not_found", HTTPStatus.NOT_FOUND)
            offers = (
                await session.execute(
                    select(MARKET_OFFER)
                    .where(
                        MARKET_OFFER.c.supplier_id == row[12],
                        MARKET_OFFER.c.catalog_product_id == row[1],
                    )
                    .order_by(MARKET_OFFER.c.price, MARKET_OFFER.c.offer_id)
                )
            ).all()
        return MarketDetailFacts(
            product_id=row[0],
            key=row[2],
            name=row[3],
            brand=row[4],
            storage=row[5],
            category=row[6],
            price=row[7],
            stock=row[8],
            currency=row[9],
            offers=tuple(_offer(item) for item in offers),
            supplier=_supplier(row),
        )


def _row(row: Sequence[Any]) -> MarketRowFacts:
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
        supplier=_supplier(row),
        offers_count=row[19],
        supplier_count=row[20],
        updated_at=row[11],
    )


async def _with_offers(
    session: AsyncSession, items: Sequence[MarketRowFacts]
) -> tuple[MarketRowFacts, ...]:
    """Attach every country offer to its supplier's market row."""
    if not items:
        return ()
    products = {item.catalog_product_id for item in items}
    suppliers = {item.supplier.id for item in items}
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
    found: dict[tuple[UUID, UUID], list[MarketOfferFacts]] = {}
    for row in rows:
        found.setdefault((row[2], row[1]), []).append(_offer(row))
    return tuple(
        replace(item, offers=tuple(found.get((item.catalog_product_id, item.supplier.id), ())))
        for item in items
    )


def _supplier(row: Sequence[Any]) -> SupplierFacts:
    return SupplierFacts(
        id=row[12],
        name=row[13],
        city=row[14],
        rating=row[16],
        delivery_days=row[17],
        min_order=row[18],
        status=row[15],
    )


def _offer(row: Sequence[Any]) -> MarketOfferFacts:
    return MarketOfferFacts(
        id=row[0],
        price=row[3],
        stock=row[4],
        sku=row[5],
        country=row[7] if row[6] == "country" else None,
        category_emoji=row[8] if row[6] == "category" else None,
        uploaded_at=row[9],
    )


async def _counts(
    session: AsyncSession, filters: MarketFilters
) -> tuple[MarketTotals, MarketFacets]:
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
