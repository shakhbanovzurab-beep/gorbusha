"""Reading the supplier's catalogue: rows, one product and its offers (G1.3)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from http import HTTPStatus
from typing import Any, cast
from uuid import UUID

from sqlalchemy import ColumnElement, Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.pagination.page import PageRequest, page_of
from gorbusha.features.catalog.application.catalog_query import (
    CODEC,
    CatalogFilters,
    filters_of,
    offer_count,
    overlap_vendors,
    page_statement,
    position_of,
)
from gorbusha.features.catalog.domain.markup import (
    MarkupKind,
    MarkupOverride,
    MarkupRule,
    MarkupScope,
    price_with_markup,
    resolve_markup,
)
from gorbusha.features.catalog.domain.places import PlaceKind, stored_place_key
from gorbusha.features.catalog.infrastructure.records import (
    CatalogProduct,
    MarketListing,
    ProductOffer,
    Vendor,
)
from gorbusha.features.catalog.infrastructure.records import (
    MarkupOverride as MarkupOverrideRecord,
)
from gorbusha.features.catalog.infrastructure.records import (
    MarkupRule as MarkupRuleRecord,
)

HUNDRED = Decimal("100")
CENTS = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class BestOfferFacts:
    """The cheapest in-stock offer of a catalogue row."""

    id: UUID
    price_list_id: UUID
    vendor_id: UUID
    vendor: str
    country: str | None
    category_emoji: str | None
    place_key: str
    price: Decimal
    stock: int | None
    sku: str | None
    uploaded_at: datetime


@dataclass(frozen=True, slots=True)
class CatalogRowFacts:
    """One product as the supplier's catalogue table shows it."""

    key: str
    name: str
    brand: str
    storage: str | None
    color: str | None
    category: str
    preferred_price_list_id: UUID | None
    preferred_place: str | None
    country_preferences: dict[str, str | None]
    offers_count: int
    overlap_vendors: int
    best_offer: BestOfferFacts
    purchase: Decimal
    sale: Decimal
    margin: Decimal
    margin_percent: Decimal
    markup_kind: str
    markup_value: Decimal
    markup_source: str | None
    stock: int | None
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class CategoryFacet:
    """A category and how many products have it."""

    value: str
    count: int


@dataclass(frozen=True, slots=True)
class VendorFacet:
    """A vendor and how many products it offers."""

    value: UUID
    label: str
    count: int


@dataclass(frozen=True, slots=True)
class CatalogTotals:
    """The counts over the filtered catalogue."""

    products: int
    offers: int
    in_stock: int
    out_of_stock: int


@dataclass(frozen=True, slots=True)
class CatalogFacets:
    """The filter values of the catalogue."""

    categories: tuple[CategoryFacet, ...]
    vendors: tuple[VendorFacet, ...]


@dataclass(frozen=True, slots=True)
class CatalogPageFacts:
    """One page of the catalogue."""

    items: tuple[CatalogRowFacts, ...]
    next_cursor: str | None
    totals: CatalogTotals
    facets: CatalogFacets


@dataclass(frozen=True, slots=True)
class OfferFacts:
    """One offer of a product."""

    id: UUID
    vendor_id: UUID
    vendor: str
    price: Decimal
    currency: str
    stock: int | None
    sku: str | None
    country: str | None
    category_emoji: str | None
    place_key: str
    price_list_id: UUID
    uploaded_at: datetime
    sale: Decimal | None = None
    margin: Decimal | None = None
    margin_percent: Decimal | None = None


@dataclass(frozen=True, slots=True)
class CatalogDetailFacts:
    """A product and every offer of it."""

    best_offer_id: UUID
    key: str
    name: str
    brand: str
    storage: str | None
    color: str | None
    category: str
    preferred_price_list_id: UUID | None
    preferred_place: str | None
    country_preferences: dict[str, str | None]
    offers: tuple[OfferFacts, ...]
    history: tuple[OfferFacts, ...]
    purchase: Decimal
    sale: Decimal
    margin: Decimal
    margin_percent: Decimal
    markup_kind: str
    markup_value: Decimal
    markup_source: str | None
    stock: int | None
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class SupplierStatFacts:
    """How often a vendor offers a product and how often it is the cheapest."""

    name: str
    wins: int
    offers: int


@dataclass(frozen=True, slots=True)
class CountryStatFacts:
    """How many offers a country brought and how often one of them was the cheapest."""

    code: str
    wins: int
    offers: int


@dataclass(frozen=True, slots=True)
class OpportunityFacts:
    """A product whose offers differ in price: the room between the cheapest and the dearest."""

    name: str
    best: Decimal
    highest: Decimal
    spread: Decimal
    margin_percent: Decimal


@dataclass(frozen=True, slots=True)
class CatalogAnalyticsFacts:
    """The catalogue's aggregates for the analytics tab."""

    products: int
    offers: int
    suppliers: int
    in_stock: int
    average_margin_percent: Decimal
    savings: Decimal
    suppliers_top: tuple[SupplierStatFacts, ...]
    countries_top: tuple[CountryStatFacts, ...]
    opportunities: tuple[OpportunityFacts, ...]


@dataclass(frozen=True, slots=True)
class _CatalogueTotals:
    """The aggregates one pass over the catalogue's rows produces."""

    wins: dict[UUID, int]
    country_wins: dict[str, int]
    opportunities: list[OpportunityFacts]
    margins: list[Decimal]
    in_stock: int


class CatalogReads:
    """Reads the supplier's catalogue in the account's scope."""

    def __init__(self, transactions: HomeTransactions) -> None:
        self._transactions = transactions

    async def products(
        self, home: Home, org_id: UUID, filters: CatalogFilters, request: PageRequest
    ) -> CatalogPageFacts:
        """One page of products with the account predicate and the toolbar's filters."""
        count = offer_count(org_id)
        overlaps = overlap_vendors(org_id)
        best = aliased(ProductOffer)
        statement = (
            select(
                CatalogProduct,
                MarketListing,
                Vendor.name,
                best,
                count.label("offers"),
                overlaps.label("overlap_vendors"),
            )
            .join(MarketListing, MarketListing.product_id == CatalogProduct.id)
            .join(best, best.id == MarketListing.best_offer_id)
            .join(Vendor, Vendor.id == best.vendor_id)
            .where(*filters_of(filters, org_id, count))
        )
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            rules, overrides = await _markup(session, org_id)
            rows: list[Any] = (
                await session.execute(
                    page_statement(
                        cast("Select[Any]", statement),
                        filters.sort,
                        request.cursor,
                        request.limit,
                        count,
                    )
                )
            ).all()
            page = page_of(
                rows,
                request,
                CODEC,
                lambda row: _row(row, rules, overrides),
                lambda row: position_of(filters.sort, row),
            )
            totals = await _totals(session, org_id, filters, count)
            facets = await _facets(session, org_id)
        return CatalogPageFacts(
            tuple(page.items),
            page.next_cursor,
            totals,
            facets,
        )

    async def all_rows(
        self, home: Home, org_id: UUID, filters: CatalogFilters, limit: int = 50_000
    ) -> tuple[CatalogRowFacts, ...]:
        """Every matching row, page by page, up to the export cap."""
        found: list[CatalogRowFacts] = []
        cursor: str | None = None
        while len(found) < limit:
            page = await self.products(
                home,
                org_id,
                filters,
                PageRequest(min(1000, limit - len(found)), cursor),
            )
            found.extend(page.items)
            cursor = page.next_cursor
            if cursor is None:
                break
        return tuple(found)

    async def offers_for_keys(
        self, home: Home, org_id: UUID, keys: Sequence[str]
    ) -> Mapping[str, tuple[OfferFacts, ...]]:
        """Every offer of these products by product key, cheapest first."""
        wanted = tuple(dict.fromkeys(key for key in keys if key))
        if not wanted:
            return {}
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            rows = (
                await session.execute(
                    select(ProductOffer, CatalogProduct, Vendor.name)
                    .join(CatalogProduct, CatalogProduct.id == ProductOffer.product_id)
                    .join(Vendor, Vendor.id == ProductOffer.vendor_id)
                    .where(
                        ProductOffer.org_id == org_id,
                        CatalogProduct.org_id == org_id,
                        CatalogProduct.key.in_(wanted),
                    )
                    .order_by(CatalogProduct.key, ProductOffer.price, ProductOffer.id)
                )
            ).all()
            rules, overrides = await _markup(session, org_id)
        found: dict[str, list[OfferFacts]] = {}
        for offer, product, vendor in rows:
            markup = resolve_markup(
                product.key,
                product.category,
                offer.vendor_id,
                rules,
                overrides.get(product.id),
            )
            sale = price_with_markup(offer.price, markup)
            found.setdefault(product.key, []).append(
                _offer(
                    offer,
                    vendor,
                    sale=sale,
                    margin=sale - offer.price,
                    margin_percent=_percent(sale - offer.price, offer.price),
                )
            )
        return {key: tuple(items) for key, items in found.items()}

    async def row(self, home: Home, org_id: UUID, key: str) -> CatalogRowFacts:
        """One product as the table shows it, for the override endpoints."""
        page = await self.products(home, org_id, CatalogFilters(key=key), PageRequest(1))
        if not page.items:
            raise AppError("product_not_found", HTTPStatus.NOT_FOUND)
        return page.items[0]

    async def product(self, home: Home, org_id: UUID, key: str) -> CatalogDetailFacts:
        """One product with all offers and the price history."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            product = await session.scalar(
                select(CatalogProduct).where(
                    CatalogProduct.org_id == org_id, CatalogProduct.key == key
                )
            )
            if product is None:
                raise AppError("product_not_found", HTTPStatus.NOT_FOUND)
            listing = await session.scalar(
                select(MarketListing).where(
                    MarketListing.org_id == org_id,
                    MarketListing.product_id == product.id,
                )
            )
            if listing is None:
                raise AppError("product_not_found", HTTPStatus.NOT_FOUND)
            offers = list(
                await session.execute(
                    select(ProductOffer, Vendor.name)
                    .join(Vendor, Vendor.id == ProductOffer.vendor_id)
                    .where(
                        ProductOffer.org_id == org_id,
                        ProductOffer.product_id == product.id,
                    )
                    .order_by(ProductOffer.price, ProductOffer.id)
                )
            )
            rules, overrides = await _markup(session, org_id)
        facts = tuple(_offer(row[0], row[1]) for row in offers)
        best = next((item for item in facts if item.id == listing.best_offer_id), None)
        if best is None:
            raise AppError("product_not_found", HTTPStatus.NOT_FOUND)
        markup = resolve_markup(
            product.key, product.category, best.vendor_id, rules, overrides.get(product.id)
        )
        sale = price_with_markup(best.price, markup)
        return CatalogDetailFacts(
            best_offer_id=listing.best_offer_id,
            key=product.key,
            name=product.name,
            brand=product.brand,
            storage=product.storage,
            color=product.color,
            category=product.category,
            preferred_price_list_id=product.preferred_price_list_id,
            preferred_place=product.preferred_place,
            country_preferences=dict(product.country_preferences),
            offers=facts,
            history=tuple(sorted(facts, key=lambda item: item.uploaded_at, reverse=True)),
            purchase=listing.purchase_price,
            sale=sale,
            margin=sale - listing.purchase_price,
            margin_percent=_percent(sale - listing.purchase_price, listing.purchase_price),
            markup_kind=markup.kind.value,
            markup_value=markup.value,
            markup_source=None if markup.source is None else markup.source.value,
            stock=listing.stock,
            updated_at=listing.updated_at,
        )

    async def analytics(self, home: Home, org_id: UUID) -> CatalogAnalyticsFacts:
        """Aggregates over the whole catalogue: offers, vendor wins and the price spread."""
        best = aliased(ProductOffer)
        highest = (
            select(func.coalesce(func.max(ProductOffer.price), Decimal("0")))
            .where(
                ProductOffer.org_id == org_id,
                ProductOffer.product_id == CatalogProduct.id,
            )
            .scalar_subquery()
        )
        statement = (
            select(CatalogProduct, MarketListing, best, highest)
            .join(MarketListing, MarketListing.product_id == CatalogProduct.id)
            .join(best, best.id == MarketListing.best_offer_id)
            .where(CatalogProduct.org_id == org_id)
        )
        vendor_offers = (
            select(ProductOffer.vendor_id, Vendor.name, func.count(ProductOffer.id))
            .join(Vendor, Vendor.id == ProductOffer.vendor_id)
            .where(ProductOffer.org_id == org_id)
            .group_by(ProductOffer.vendor_id, Vendor.name)
        )
        country_offers = (
            select(ProductOffer.place_code, func.count(ProductOffer.id))
            .where(
                ProductOffer.org_id == org_id,
                ProductOffer.place_kind == PlaceKind.COUNTRY.value,
                ProductOffer.place_code.is_not(None),
            )
            .group_by(ProductOffer.place_code)
        )
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            rows = (await session.execute(statement)).all()
            vendors = (await session.execute(vendor_offers)).all()
            countries = (await session.execute(country_offers)).all()
            rules, overrides = await _markup(session, org_id)
        totals = _catalogue_totals(rows, rules, overrides)
        stats = _supplier_stats(vendors, totals.wins)
        opportunities = sorted(totals.opportunities, key=lambda item: item.spread, reverse=True)
        return CatalogAnalyticsFacts(
            products=len(rows),
            offers=sum(item.offers for item in stats),
            suppliers=len(stats),
            in_stock=totals.in_stock,
            average_margin_percent=_average_margin(totals.margins),
            savings=sum((item.spread for item in opportunities), Decimal("0")),
            suppliers_top=tuple(
                sorted(stats, key=lambda item: (item.wins, item.offers), reverse=True)[:8]
            ),
            countries_top=_country_stats(countries, totals.country_wins),
            opportunities=tuple(opportunities[:8]),
        )


def _catalogue_totals(
    rows: Sequence[Any],
    rules: tuple[MarkupRule, ...],
    overrides: dict[UUID, MarkupOverride],
) -> _CatalogueTotals:
    """One pass over the rows: wins, stock, margins and price spreads."""
    wins: dict[UUID, int] = {}
    country_wins: dict[str, int] = {}
    opportunities: list[OpportunityFacts] = []
    margins: list[Decimal] = []
    in_stock = 0
    for product, listing, offer, top in rows:
        wins[offer.vendor_id] = wins.get(offer.vendor_id, 0) + 1
        if offer.place_kind == PlaceKind.COUNTRY.value and offer.place_code:
            code = offer.place_code
            country_wins[code] = country_wins.get(code, 0) + 1
        if listing.stock is not None and listing.stock > 0:
            in_stock += 1
        markup = resolve_markup(
            product.key,
            product.category,
            offer.vendor_id,
            rules,
            overrides.get(product.id),
        )
        margin = price_with_markup(listing.purchase_price, markup) - listing.purchase_price
        margin_percent = _percent(margin, listing.purchase_price)
        margins.append(margin_percent)
        if top > listing.purchase_price:
            opportunities.append(
                OpportunityFacts(
                    name=product.name,
                    best=listing.purchase_price,
                    highest=top,
                    spread=top - listing.purchase_price,
                    margin_percent=margin_percent,
                )
            )
    return _CatalogueTotals(wins, country_wins, opportunities, margins, in_stock)


def _supplier_stats(vendors: Sequence[Any], wins: dict[UUID, int]) -> tuple[SupplierStatFacts, ...]:
    """Each vendor's offers and how often one of them was the cheapest."""
    return tuple(
        SupplierStatFacts(name=name, wins=wins.get(vendor_id, 0), offers=count)
        for vendor_id, name, count in vendors
    )


def _country_stats(
    countries: Sequence[Any], country_wins: dict[str, int]
) -> tuple[CountryStatFacts, ...]:
    """The countries with the most offers, and their wins, at most eight."""
    return tuple(
        sorted(
            (
                CountryStatFacts(code=code, wins=country_wins.get(code, 0), offers=count)
                for code, count in countries
                if code is not None
            ),
            key=lambda item: (item.offers, item.wins),
            reverse=True,
        )[:8]
    )


def _average_margin(margins: Sequence[Decimal]) -> Decimal:
    """The mean margin as a percent, or zero when no row carried one."""
    if not margins:
        return Decimal("0")
    return (sum(margins, Decimal("0")) / Decimal(len(margins))).quantize(
        CENTS, rounding=ROUND_HALF_UP
    )


def _row(
    row: Sequence[Any],
    rules: tuple[MarkupRule, ...],
    overrides: dict[UUID, MarkupOverride],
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
        margin_percent=_percent(margin, best.price),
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


def _offer(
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


def _percent(margin: Decimal, purchase: Decimal) -> Decimal:
    if purchase <= 0:
        return Decimal("0")
    return (margin / purchase * HUNDRED).quantize(CENTS, rounding=ROUND_HALF_UP)


async def _markup(
    session: AsyncSession, org_id: UUID
) -> tuple[tuple[MarkupRule, ...], dict[UUID, MarkupOverride]]:
    rules = tuple(
        MarkupRule(
            id=row.id,
            scope=MarkupScope(row.scope),
            target=row.target,
            kind=MarkupKind(row.kind),
            value=row.value,
            active=row.active,
            priority=row.priority,
        )
        for row in await session.scalars(
            select(MarkupRuleRecord).where(MarkupRuleRecord.org_id == org_id)
        )
    )
    overrides = {
        row.product_id: MarkupOverride(MarkupKind(row.kind), row.value)
        for row in await session.scalars(
            select(MarkupOverrideRecord).where(MarkupOverrideRecord.org_id == org_id)
        )
    }
    return rules, overrides


async def _totals(
    session: AsyncSession, org_id: UUID, filters: CatalogFilters, count: ColumnElement[int]
) -> CatalogTotals:
    in_stock, out_of_stock = (
        MarketListing.stock > 0,
        or_(MarketListing.stock == 0, MarketListing.stock.is_(None)),
    )
    values = (
        await session.execute(
            select(
                func.count(CatalogProduct.id),
                func.coalesce(func.sum(count), 0),
                func.count().filter(in_stock),
                func.count().filter(out_of_stock),
            )
            .select_from(CatalogProduct)
            .join(MarketListing, MarketListing.product_id == CatalogProduct.id)
            .where(*filters_of(filters, org_id, count))
        )
    ).one()
    return CatalogTotals(int(values[0]), int(values[1]), int(values[2]), int(values[3]))


async def _facets(session: AsyncSession, org_id: UUID) -> CatalogFacets:
    categories = [
        CategoryFacet(row[0], int(row[1]))
        for row in await session.execute(
            select(CatalogProduct.category, func.count())
            .where(CatalogProduct.org_id == org_id)
            .group_by(CatalogProduct.category)
            .order_by(func.count().desc(), CatalogProduct.category)
        )
    ]
    vendors = [
        VendorFacet(row[0], row[1], int(row[2]))
        for row in await session.execute(
            select(Vendor.id, Vendor.name, func.count(func.distinct(ProductOffer.product_id)))
            .join(ProductOffer, ProductOffer.vendor_id == Vendor.id)
            .where(Vendor.org_id == org_id, ProductOffer.org_id == org_id)
            .group_by(Vendor.id, Vendor.name)
            .order_by(Vendor.name)
        )
    ]
    return CatalogFacets(tuple(categories), tuple(vendors))
