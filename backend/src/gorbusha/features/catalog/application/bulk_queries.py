"""The whole supplier catalogue in one read for the bulk snapshot.

The listing rows are joined in one statement; the offer count and the worst place
overlap are counted from one small offer projection in Python, so no correlated
subquery runs per product. The fingerprint is taken in the same repeatable-read
transaction as the rows, so a published snapshot is one consistent state.
"""

import asyncio
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, cast
from uuid import UUID

from sqlalchemy import Select, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.account_markup import account_markup
from gorbusha.features.catalog.application.catalog_facts import (
    BestOfferFacts,
    CatalogFacets,
    CatalogPageFacts,
    CatalogRowFacts,
    CatalogTotals,
    CategoryFacet,
    VendorFacet,
)
from gorbusha.features.catalog.application.snapshot_state import (
    change_total,
    read_in_batches,
    state_fingerprint,
)
from gorbusha.features.catalog.domain.markup import (
    Markup,
    MarkupOverride,
    MarkupRule,
    MarkupScope,
    price_with_markup,
    resolve_markup,
)
from gorbusha.features.catalog.domain.places import PlaceKind, stored_place_key
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.catalog.infrastructure.records import CatalogProduct, ProductOffer, Vendor


@dataclass(frozen=True, slots=True)
class SupplierSource:
    """A complete supplier read: the rows and the fingerprint of their state."""

    facts: CatalogPageFacts
    fingerprint: str


def supplier_rows_statement(org_id: UUID) -> Select[Any]:
    """Every catalogue row joined to its listing, best offer and vendor in one pass."""
    best = aliased(ProductOffer)
    return cast(
        "Select[Any]",
        select(CatalogProduct, MarketListing, Vendor.name, best)
        .join(MarketListing, MarketListing.product_id == CatalogProduct.id)
        .join(best, best.id == MarketListing.best_offer_id)
        .join(Vendor, Vendor.id == best.vendor_id)
        .where(
            CatalogProduct.org_id == org_id,
            MarketListing.org_id == org_id,
            best.org_id == org_id,
            Vendor.org_id == org_id,
        )
        .order_by(CatalogProduct.name, CatalogProduct.id),
    )


def supplier_offers_statement(org_id: UUID) -> Select[Any]:
    """The fields the offer count and the place overlap are counted from."""
    return cast(
        "Select[Any]",
        select(
            ProductOffer.product_id,
            ProductOffer.vendor_id,
            ProductOffer.place_kind,
            ProductOffer.place_code,
            ProductOffer.place_emoji,
        ).where(ProductOffer.org_id == org_id),
    )


def supplier_fingerprint_statement(org_id: UUID) -> Select[Any]:
    """A cheap identity of the supplier catalogue: rows, last change and vendor names."""
    vendors = (
        select(func.md5(func.coalesce(func.string_agg(Vendor.name, "|"), "")))
        .where(Vendor.org_id == org_id)
        .scalar_subquery()
    )
    return cast(
        "Select[Any]",
        select(
            func.count(MarketListing.id),
            func.max(MarketListing.updated_at),
            change_total(MarketListing.updated_at),
            vendors,
        ).where(MarketListing.org_id == org_id),
    )


async def supplier_fingerprint(transactions: Transactions, org_id: UUID) -> str:
    """The current fingerprint of the supplier catalogue, without building the rows."""
    async with transactions.begin(
        TenancyScope(org_id=org_id), read_only=True, repeatable=True
    ) as session:
        return await _supplier_state(session, org_id)


async def _supplier_state(session: AsyncSession, org_id: UUID) -> str:
    return state_fingerprint((await session.execute(supplier_fingerprint_statement(org_id))).all())


async def supplier_source(transactions: Transactions, org_id: UUID) -> SupplierSource:
    """Every supplier row with the fingerprint of the same repeatable-read state."""
    async with transactions.begin(
        TenancyScope(org_id=org_id), read_only=True, repeatable=True
    ) as session:
        # bulk-чтение соединяет тысячи строк: вложенный цикл на них квадратичен, а оценки
        # планировщика после импорта ещё не обновлены, поэтому хеш-соединение задаётся явно.
        await session.execute(text("SET LOCAL enable_nestloop = off"))
        rows = await read_in_batches(session, supplier_rows_statement(org_id))
        offers = await read_in_batches(session, supplier_offers_statement(org_id))
        rules, overrides = await account_markup(session, org_id)
        vendors = await _vendor_facets(session, org_id)
        fingerprint = await _supplier_state(session, org_id)

    def page() -> CatalogPageFacts:
        facts = _supplier_facts(rows, *_offer_stats(offers), rules, overrides)
        facets = CatalogFacets(_category_facets(facts), vendors)
        return CatalogPageFacts(facts, None, _supplier_totals(facts), facets)

    # Соединение уже отдано, а сборка тысяч строк не занимает event loop.
    return SupplierSource(await asyncio.to_thread(page), fingerprint)


async def _vendor_facets(session: AsyncSession, org_id: UUID) -> tuple[VendorFacet, ...]:
    """Every vendor of the account and how many products it offers."""
    rows = await session.execute(
        select(Vendor.id, Vendor.name, func.count(func.distinct(ProductOffer.product_id)))
        .join(ProductOffer, ProductOffer.vendor_id == Vendor.id)
        .where(Vendor.org_id == org_id, ProductOffer.org_id == org_id)
        .group_by(Vendor.id, Vendor.name)
        .order_by(Vendor.name)
    )
    return tuple(VendorFacet(row[0], row[1], int(row[2])) for row in rows)


def _offer_stats(
    offers: Sequence[Sequence[Any]],
) -> tuple[dict[UUID, int], dict[UUID, int]]:
    """The offer count and the worst same-place vendor overlap of every product."""
    counts: dict[UUID, int] = {}
    places: dict[UUID, dict[tuple[object, object, object], set[UUID]]] = defaultdict(dict)
    for product_id, vendor_id, kind, code, emoji in offers:
        counts[product_id] = counts.get(product_id, 0) + 1
        per_place = places[product_id].setdefault((kind, code, emoji), set())
        per_place.add(vendor_id)
    overlaps = {
        product_id: max((len(vendors) for vendors in per_place.values()), default=0)
        for product_id, per_place in places.items()
    }
    return counts, overlaps


def _supplier_facts(
    rows: Sequence[Sequence[Any]],
    counts: dict[UUID, int],
    overlaps: dict[UUID, int],
    rules: tuple[MarkupRule, ...],
    overrides: Mapping[UUID, MarkupOverride],
) -> tuple[CatalogRowFacts, ...]:
    """Build the facts while resolving a shared category/vendor markup only once."""
    product_targets = {
        rule.target for rule in rules if rule.active and rule.scope is MarkupScope.PRODUCT
    }
    cache: dict[tuple[object, ...], Markup] = {}
    facts: list[CatalogRowFacts] = []
    for product, listing, vendor_name, best in rows:
        override = overrides.get(product.id)
        if override is None and product.key not in product_targets:
            key: tuple[object, ...] = (product.category, best.vendor_id)
        else:
            key = (
                product.key,
                product.category,
                best.vendor_id,
                None if override is None else (override.kind, override.value),
            )
        markup = cache.get(key)
        if markup is None:
            markup = resolve_markup(product.key, product.category, best.vendor_id, rules, override)
            cache[key] = markup
        sale = price_with_markup(best.price, markup)
        margin = sale - best.price
        facts.append(
            CatalogRowFacts(
                key=product.key,
                name=product.name,
                brand=product.brand,
                storage=product.storage,
                color=product.color,
                category=product.category,
                preferred_price_list_id=product.preferred_price_list_id,
                preferred_place=product.preferred_place,
                country_preferences=dict(product.country_preferences),
                offers_count=counts.get(product.id, 0),
                overlap_vendors=overlaps.get(product.id, 0),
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
        )
    return tuple(facts)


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


def _percent(margin: Decimal, purchase: Decimal) -> Decimal:
    if purchase <= 0:
        return Decimal("0")
    return (margin / purchase * Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _category_facets(facts: Sequence[CatalogRowFacts]) -> tuple[CategoryFacet, ...]:
    counts = Counter(fact.category for fact in facts)
    return tuple(
        CategoryFacet(value, count)
        for value, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    )


def _supplier_totals(facts: Sequence[CatalogRowFacts]) -> CatalogTotals:
    in_stock = sum(1 for fact in facts if fact.stock is not None and fact.stock > 0)
    return CatalogTotals(
        products=len(facts),
        offers=sum(fact.offers_count for fact in facts),
        in_stock=in_stock,
        out_of_stock=len(facts) - in_stock,
    )
