"""The totals and filter facets above the supplier's catalogue."""

from uuid import UUID

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.catalog.application.catalog_facts import (
    CatalogFacets,
    CatalogTotals,
    CategoryFacet,
    VendorFacet,
)
from gorbusha.features.catalog.application.catalog_query import CatalogFilters, filters_of
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.catalog.infrastructure.records import CatalogProduct, ProductOffer, Vendor


async def catalog_totals(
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


async def catalog_facets(session: AsyncSession, org_id: UUID) -> CatalogFacets:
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
