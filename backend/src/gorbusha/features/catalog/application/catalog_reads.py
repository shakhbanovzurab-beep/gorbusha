"""Reading the supplier's catalogue: rows, one product and its offers (G1.3)."""

from collections.abc import Mapping, Sequence
from http import HTTPStatus
from typing import Any, cast
from uuid import UUID

from sqlalchemy import ColumnElement, Select, select
from sqlalchemy.orm import aliased

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.pagination.page import PageRequest, page_of
from gorbusha.features.catalog.application.account_markup import account_markup
from gorbusha.features.catalog.application.catalog_analytics import catalogue_analytics
from gorbusha.features.catalog.application.catalog_facets import catalog_facets, catalog_totals
from gorbusha.features.catalog.application.catalog_facts import (
    CatalogAnalyticsFacts,
    CatalogDetailFacts,
    CatalogPageFacts,
    CatalogRowFacts,
    OfferFacts,
)
from gorbusha.features.catalog.application.catalog_query import (
    CODEC,
    CatalogFilters,
    filters_of,
    offer_count,
    overlap_vendors,
    page_statement,
    position_of,
)
from gorbusha.features.catalog.application.catalog_rows import offer_facts, percent_of, row_facts
from gorbusha.features.catalog.domain.markup import price_with_markup, resolve_markup
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.catalog.infrastructure.records import CatalogProduct, ProductOffer, Vendor


class CatalogReads:
    """Reads the supplier's catalogue in the account's scope."""

    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    async def products(
        self, org_id: UUID, filters: CatalogFilters, request: PageRequest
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
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            rules, overrides = await account_markup(session, org_id)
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
                lambda row: row_facts(row, rules, overrides),
                lambda row: position_of(filters.sort, row),
            )
            totals = await catalog_totals(session, org_id, filters, count)
            facets = await catalog_facets(session, org_id)
        return CatalogPageFacts(
            tuple(page.items),
            page.next_cursor,
            totals,
            facets,
        )

    async def all_rows(
        self, org_id: UUID, filters: CatalogFilters, limit: int = 50_000
    ) -> tuple[CatalogRowFacts, ...]:
        """Every matching row, page by page, up to the export cap."""
        found: list[CatalogRowFacts] = []
        cursor: str | None = None
        while len(found) < limit:
            page = await self.products(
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
        self, org_id: UUID, keys: Sequence[str], conditions: Sequence[ColumnElement[bool]] = ()
    ) -> Mapping[str, tuple[OfferFacts, ...]]:
        """The offers of these products that meet the conditions, cheapest first, by key."""
        wanted = tuple(dict.fromkeys(key for key in keys if key))
        if not wanted:
            return {}
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            rows = (
                await session.execute(
                    select(ProductOffer, CatalogProduct, Vendor.name)
                    .join(CatalogProduct, CatalogProduct.id == ProductOffer.product_id)
                    .join(Vendor, Vendor.id == ProductOffer.vendor_id)
                    .where(
                        ProductOffer.org_id == org_id,
                        CatalogProduct.org_id == org_id,
                        CatalogProduct.key.in_(wanted),
                        *conditions,
                    )
                    .order_by(CatalogProduct.key, ProductOffer.price, ProductOffer.id)
                )
            ).all()
            rules, overrides = await account_markup(session, org_id)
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
                offer_facts(
                    offer,
                    vendor,
                    sale=sale,
                    margin=sale - offer.price,
                    margin_percent=percent_of(sale - offer.price, offer.price),
                )
            )
        return {key: tuple(items) for key, items in found.items()}

    async def row(self, org_id: UUID, key: str) -> CatalogRowFacts:
        """One product as the table shows it, for the override endpoints."""
        page = await self.products(org_id, CatalogFilters(key=key), PageRequest(1))
        if not page.items:
            raise AppError("product_not_found", HTTPStatus.NOT_FOUND)
        return page.items[0]

    async def product(self, org_id: UUID, key: str) -> CatalogDetailFacts:
        """One product with all offers and the price history."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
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
                    .where(ProductOffer.org_id == org_id, ProductOffer.product_id == product.id)
                    .order_by(ProductOffer.price, ProductOffer.id)
                )
            )
            rules, overrides = await account_markup(session, org_id)
        facts = tuple(offer_facts(row[0], row[1]) for row in offers)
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
            margin_percent=percent_of(sale - listing.purchase_price, listing.purchase_price),
            markup_kind=markup.kind.value,
            markup_value=markup.value,
            markup_source=None if markup.source is None else markup.source.value,
            stock=listing.stock,
            updated_at=listing.updated_at,
        )

    async def analytics(self, org_id: UUID) -> CatalogAnalyticsFacts:
        """Aggregates over the whole catalogue: offers, vendor wins and the price spread."""
        return await catalogue_analytics(self._transactions, org_id)
