"""Catalogue reads for the analytics projection (G6.1)."""

from collections.abc import Collection, Mapping
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.catalog.contracts.analytics import (
    CatalogAnalytics,
    MarketSnapshot,
    SupplierCatalogSnapshot,
)
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.catalog.infrastructure.records import CatalogProduct, PriceList, ProductOffer


class CatalogAnalyticsReader(CatalogAnalytics):
    """Reads the database; the sweep transaction sees every supplier."""

    async def supplier_snapshots(
        self, session: AsyncSession, account_ids: Collection[UUID]
    ) -> Mapping[UUID, SupplierCatalogSnapshot]:
        if not account_ids:
            return {}
        rows = (
            await session.execute(
                select(MarketListing.org_id, MarketListing.stock, CatalogProduct.category)
                .join(CatalogProduct, CatalogProduct.id == MarketListing.product_id)
                .where(MarketListing.org_id.in_(list(account_ids)))
                .order_by(MarketListing.org_id)
            )
        ).all()
        categories: dict[UUID, dict[str, int]] = {}
        grouped: dict[UUID, list[int | None]] = {}
        for account_id, stock, category in rows:
            grouped.setdefault(account_id, []).append(stock)
            categories.setdefault(account_id, {})[category] = (
                categories.setdefault(account_id, {}).get(category, 0) + 1
            )
        fresh = await session.execute(
            select(PriceList.org_id, func.max(PriceList.processed_at))
            .where(
                PriceList.org_id.in_(list(account_ids)),
                PriceList.status == "ready",
                PriceList.processed_at.is_not(None),
            )
            .group_by(PriceList.org_id)
        )
        last_import = {org_id: at for org_id, at in fresh}
        found: dict[UUID, SupplierCatalogSnapshot] = {}
        for account_id, stocks in grouped.items():
            found[account_id] = SupplierCatalogSnapshot(
                products=len(stocks),
                in_stock=sum(1 for stock in stocks if stock is not None and stock > 0),
                out_of_stock=sum(1 for stock in stocks if stock == 0),
                no_stock=sum(1 for stock in stocks if stock is None),
                categories=tuple(
                    sorted(categories[account_id].items(), key=lambda item: (-item[1], item[0]))
                ),
                last_import_at=last_import.get(account_id),
            )
        return found

    async def supplier_ids_changed(
        self, session: AsyncSession, start: datetime, end: datetime
    ) -> tuple[UUID, ...]:
        changed = select(MarketListing.org_id).where(
            MarketListing.updated_at >= start, MarketListing.updated_at < end
        )
        parsed = select(PriceList.org_id).where(
            PriceList.processed_at >= start, PriceList.processed_at < end
        )
        rows = await session.execute(changed.union(parsed))
        return tuple(row[0] for row in rows)

    async def product_categories(
        self, session: AsyncSession, product_ids: Collection[UUID]
    ) -> Mapping[UUID, str]:
        if not product_ids:
            return {}
        rows = await session.execute(
            select(CatalogProduct.id, CatalogProduct.category).where(
                CatalogProduct.id.in_(list(product_ids))
            )
        )
        return {product_id: category for product_id, category in rows}

    async def product_brands(
        self, session: AsyncSession, product_ids: Collection[UUID]
    ) -> Mapping[UUID, str]:
        if not product_ids:
            return {}
        rows = await session.execute(
            select(CatalogProduct.id, CatalogProduct.brand).where(
                CatalogProduct.id.in_(list(product_ids))
            )
        )
        return {product_id: brand for product_id, brand in rows}

    async def brands_for_skus(
        self, session: AsyncSession, skus: Collection[str]
    ) -> Mapping[str, str]:
        wanted = tuple({sku for sku in skus if sku})
        if not wanted:
            return {}
        rows = await session.execute(
            select(ProductOffer.sku, CatalogProduct.brand)
            .join(CatalogProduct, CatalogProduct.id == ProductOffer.product_id)
            .where(ProductOffer.sku.in_(wanted))
            .distinct()
        )
        found: dict[str, str] = {}
        for sku, brand in rows:
            if sku:
                found.setdefault(str(sku), str(brand))
        return found

    async def market_snapshot(self, session: AsyncSession) -> MarketSnapshot:
        totals = (
            (
                await session.execute(
                    text(
                        "SELECT count(*) AS products, count(DISTINCT supplier_id) AS suppliers, "
                        "coalesce(sum(CASE WHEN stock IS NULL THEN 1 ELSE 0 END), 0) AS no_stock, "
                        "coalesce(sum(CASE WHEN stock = 0 THEN 1 ELSE 0 END), 0) AS out_of_stock, "
                        "coalesce(sum(CASE WHEN stock > 0 THEN 1 ELSE 0 END), 0) AS in_stock, "
                        "coalesce(avg(sale_price), 0) AS average_price "
                        "FROM market_catalog"
                    )
                )
            )
            .mappings()
            .one()
        )
        categories = await session.execute(
            text("SELECT category, count(*) FROM market_catalog GROUP BY category")
        )
        offers = (
            (
                await session.execute(
                    text(
                        "SELECT count(*) AS offers, "
                        "count(*) FILTER (WHERE stock > 0) AS in_stock "
                        "FROM market_offers"
                    )
                )
            )
            .mappings()
            .one()
        )
        return MarketSnapshot(
            products=int(totals["products"]),
            suppliers=int(totals["suppliers"]),
            in_stock=int(totals["in_stock"]),
            out_of_stock=int(totals["out_of_stock"]),
            no_stock=int(totals["no_stock"]),
            offers=int(offers["offers"]),
            in_stock_offers=int(offers["in_stock"]),
            average_price=Decimal(str(totals["average_price"])),
            categories=tuple(
                sorted(
                    ((str(category), int(count)) for category, count in categories),
                    key=lambda item: (-item[1], item[0]),
                )
            ),
        )

    async def supplier_product_counts(
        self, session: AsyncSession, account_ids: Collection[UUID]
    ) -> Mapping[UUID, int]:
        if not account_ids:
            return {}
        rows = await session.execute(
            select(MarketListing.org_id, func.count())
            .where(MarketListing.org_id.in_(list(account_ids)))
            .group_by(MarketListing.org_id)
        )
        return {account_id: count for account_id, count in rows}


CATALOG_ANALYTICS_READER = CatalogAnalyticsReader()
