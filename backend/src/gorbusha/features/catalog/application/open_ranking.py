"""The market ranked for the open catalogue: one best offer per product, then the filters."""

from typing import Any
from uuid import UUID

import sqlalchemy as sa
from sqlalchemy import func, select
from sqlalchemy.sql.selectable import Subquery

from gorbusha.core.db.search import fields_condition
from gorbusha.core.search import parse_search
from gorbusha.features.catalog.application.market_query import MARKET
from gorbusha.features.catalog.application.open_cursors import named_position
from gorbusha.features.catalog.contracts.open import OpenProductFilter
from gorbusha.features.catalog.infrastructure.records import CatalogProduct, ProductOffer


def ranked_market(kind: str, org_id: UUID, filters: OpenProductFilter) -> Subquery:
    """The market rows with one best offer per product, before the filters."""
    supplier_conditions: list[Any] = []
    if kind == "supplier":
        supplier_conditions.append(MARKET.c.supplier_id == org_id)
    elif filters.supplier_id is not None:
        supplier_conditions.append(MARKET.c.supplier_id == filters.supplier_id)
    return (
        select(
            MARKET.c.listing_id,
            MARKET.c.catalog_product_id,
            MARKET.c.product_key,
            MARKET.c.name,
            MARKET.c.brand,
            MARKET.c.sale_price,
            MARKET.c.currency,
            MARKET.c.stock,
            MARKET.c.sku,
            MARKET.c.supplier_id,
            MARKET.c.supplier_name,
            MARKET.c.updated_at,
            MARKET.c.category,
            (
                sa.select(ProductOffer.place_code)
                .where(
                    ProductOffer.org_id == MARKET.c.supplier_id,
                    ProductOffer.product_id == MARKET.c.catalog_product_id,
                    ProductOffer.place_kind == "country",
                    ProductOffer.place_code.is_not(None),
                )
                .order_by(ProductOffer.price, ProductOffer.id)
                .limit(1)
                .correlate(MARKET)
                .scalar_subquery()
                .label("country")
            ),
            func.row_number()
            .over(
                partition_by=MARKET.c.product_key,
                order_by=(MARKET.c.sale_price, MARKET.c.listing_id),
            )
            .label("rank"),
        )
        .where(*supplier_conditions)
        .subquery("ranked")
    )


def page_conditions(ranked: Subquery, filters: OpenProductFilter) -> list[Any]:
    """The outer predicates of the ranked market page."""
    conditions: list[Any] = [ranked.c.rank == 1]
    search = parse_search(filters.query or "")
    conditions.append(
        fields_condition(
            [ranked.c.name, ranked.c.brand, ranked.c.category, ranked.c.sku],
            " ".join(search.tokens),
        )
    )
    if search.min_price is not None:
        conditions.append(ranked.c.sale_price >= search.min_price)
    if search.max_price is not None:
        conditions.append(ranked.c.sale_price <= search.max_price)
    if filters.category:
        conditions.append(
            ranked.c.catalog_product_id.in_(
                select(CatalogProduct.id).where(CatalogProduct.category == filters.category)
            )
        )
    if filters.product_id is not None:
        conditions.append(ranked.c.catalog_product_id == filters.product_id)
    after = named_position(filters.cursor)
    if after is not None:
        name, listing_id = after
        conditions.append(
            sa.or_(
                ranked.c.name > name,
                sa.and_(ranked.c.name == name, ranked.c.listing_id > listing_id),
            )
        )
    return conditions
