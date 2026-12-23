"""The catalogue's charts: offers, vendor wins, margins and the price spread."""

import asyncio
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import aliased

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.account_markup import account_markup
from gorbusha.features.catalog.application.catalog_facts import (
    CatalogAnalyticsFacts,
    CountryStatFacts,
    OpportunityFacts,
    SupplierStatFacts,
)
from gorbusha.features.catalog.application.catalog_rows import CENTS, percent_of
from gorbusha.features.catalog.domain.markup import (
    MarkupOverride,
    MarkupRule,
    price_with_markup,
    resolve_markup,
)
from gorbusha.features.catalog.domain.places import PlaceKind
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.catalog.infrastructure.records import CatalogProduct, ProductOffer, Vendor


@dataclass(frozen=True, slots=True)
class _CatalogueTotals:
    """The aggregates one pass over the catalogue's rows produces."""

    wins: dict[UUID, int]
    country_wins: dict[str, int]
    opportunities: list[OpportunityFacts]
    margins: list[Decimal]
    in_stock: int


async def catalogue_analytics(transactions: Transactions, org_id: UUID) -> CatalogAnalyticsFacts:
    """Aggregates over the whole catalogue: offers, vendor wins and the price spread."""
    best = aliased(ProductOffer)
    highest = (
        select(func.coalesce(func.max(ProductOffer.price), Decimal("0")))
        .where(ProductOffer.org_id == org_id, ProductOffer.product_id == CatalogProduct.id)
        .scalar_subquery()
        .label("highest")
    )
    # Весь каталог: только столбцы расчёта, полные объекты ORM стоили втрое дороже запроса.
    statement = (
        select(
            CatalogProduct.id,
            CatalogProduct.key,
            CatalogProduct.name,
            CatalogProduct.category,
            best.vendor_id,
            best.place_kind,
            best.place_code,
            MarketListing.stock,
            MarketListing.purchase_price,
            highest,
        )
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
    async with transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
        rows = (await session.execute(statement)).all()
        vendors = (await session.execute(vendor_offers)).all()
        countries = (await session.execute(country_offers)).all()
        rules, overrides = await account_markup(session, org_id)
    # Проход по тысячам товаров не занимает цикл событий, на котором ждут другие запросы.
    totals = await asyncio.to_thread(_catalogue_totals, rows, rules, overrides)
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
    overrides: Mapping[UUID, MarkupOverride],
) -> _CatalogueTotals:
    """One pass over the rows: wins, stock, margins and price spreads."""
    wins: dict[UUID, int] = {}
    country_wins: dict[str, int] = {}
    opportunities: list[OpportunityFacts] = []
    margins: list[Decimal] = []
    in_stock = 0
    for row in rows:
        wins[row.vendor_id] = wins.get(row.vendor_id, 0) + 1
        if row.place_kind == PlaceKind.COUNTRY.value and row.place_code:
            country_wins[row.place_code] = country_wins.get(row.place_code, 0) + 1
        if row.stock is not None and row.stock > 0:
            in_stock += 1
        markup = resolve_markup(row.key, row.category, row.vendor_id, rules, overrides.get(row.id))
        margin = price_with_markup(row.purchase_price, markup) - row.purchase_price
        margin_percent = percent_of(margin, row.purchase_price)
        margins.append(margin_percent)
        if row.highest > row.purchase_price:
            opportunities.append(
                OpportunityFacts(
                    name=row.name,
                    best=row.purchase_price,
                    highest=row.highest,
                    spread=row.highest - row.purchase_price,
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
