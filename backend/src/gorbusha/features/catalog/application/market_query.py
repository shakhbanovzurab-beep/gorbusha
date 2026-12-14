"""What the store market lists and in which order (G1.5).

The rows come from the `market_catalog` view, which is owned by the migration role and
exposes only sale fields and the supplier profile. The view is not a mapped table: this
module names its columns with a Core `table()` and builds the same keyset pages as the
supplier catalogue.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, cast
from uuid import UUID

import sqlalchemy as sa
from pydantic import BaseModel
from sqlalchemy import ColumnElement, Select

from gorbusha.core.pagination.cursor import CursorCodec
from gorbusha.core.pagination.keyset import Keyset
from gorbusha.features.catalog.application.catalog_query import StockFilter

MARKET = sa.table(
    "market_catalog",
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
    sa.column("offers_count", sa.Integer()),
    sa.column("supplier_count", sa.Integer()),
    sa.column("country_preferences", sa.JSON()),
    sa.column("color", sa.Text()),
)

MARKET_OFFER = sa.table(
    "market_offers",
    sa.column("offer_id", sa.Uuid()),
    sa.column("supplier_id", sa.Uuid()),
    sa.column("catalog_product_id", sa.Uuid()),
    sa.column("price", sa.Numeric(14, 2)),
    sa.column("stock", sa.Integer()),
    sa.column("sku", sa.Text()),
    sa.column("place_kind", sa.Text()),
    sa.column("place_code", sa.Text()),
    sa.column("place_emoji", sa.Text()),
    sa.column("uploaded_at", sa.DateTime(timezone=True)),
    sa.column("price_list_id", sa.Uuid()),
)


class MarketSort(StrEnum):
    """The order of the store market."""

    NAME = "name"
    PRICE_ASC = "price-asc"
    PRICE_DESC = "price-desc"
    OFFERS_DESC = "offers-desc"
    STOCK_DESC = "stock-desc"
    UPDATED_DESC = "updated-desc"


@dataclass(frozen=True, slots=True)
class MarketFilters:
    """The market toolbar."""

    query: str | None = None
    suppliers: tuple[UUID, ...] = ()
    categories: tuple[str, ...] = ()
    stock: StockFilter = StockFilter.ALL
    min_price: Decimal | None = None
    max_price: Decimal | None = None
    sort: MarketSort = MarketSort.NAME


class MarketPosition(BaseModel):
    """The last market row's sort value and listing id."""

    value: str
    id: UUID


CODEC: CursorCodec[MarketPosition] = CursorCodec("catalog.market", MarketPosition)


def filters_of(filters: MarketFilters) -> list[ColumnElement[bool]]:
    """The toolbar predicates; the view already limits suppliers to active accounts."""
    found: list[ColumnElement[bool]] = []
    if filters.query:
        escaped = filters.query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{escaped}%"
        found.append(
            sa.or_(
                MARKET.c.name.ilike(pattern, escape="\\"),
                MARKET.c.brand.ilike(pattern, escape="\\"),
                MARKET.c.sku.ilike(pattern, escape="\\"),
            )
        )
    if filters.suppliers:
        found.append(MARKET.c.supplier_id.in_(filters.suppliers))
    if filters.categories:
        found.append(MARKET.c.category.in_(filters.categories))
    if filters.stock is StockFilter.IN:
        found.append(MARKET.c.stock > 0)
    elif filters.stock is StockFilter.OUT:
        found.append(sa.or_(MARKET.c.stock == 0, MARKET.c.stock.is_(None)))
    if filters.min_price is not None:
        found.append(MARKET.c.sale_price >= filters.min_price)
    if filters.max_price is not None:
        found.append(MARKET.c.sale_price <= filters.max_price)
    return found


def keyset_of(sort: MarketSort) -> Keyset:
    """The market's sort key and direction."""
    if sort is MarketSort.PRICE_ASC:
        return Keyset((_column(MARKET.c.sale_price), _column(MARKET.c.listing_id)))
    if sort is MarketSort.PRICE_DESC:
        return Keyset((_column(MARKET.c.sale_price), _column(MARKET.c.listing_id)), descending=True)
    if sort is MarketSort.OFFERS_DESC:
        return Keyset(
            (_column(MARKET.c.offers_count), _column(MARKET.c.listing_id)), descending=True
        )
    if sort is MarketSort.STOCK_DESC:
        return Keyset((_column(MARKET.c.stock), _column(MARKET.c.listing_id)), descending=True)
    if sort is MarketSort.UPDATED_DESC:
        return Keyset((_column(MARKET.c.updated_at), _column(MARKET.c.listing_id)), descending=True)
    return Keyset((_column(MARKET.c.name), _column(MARKET.c.listing_id)))


def after_of(sort: MarketSort, token: str | None) -> tuple[object, ...] | None:
    """The cursor's typed key values."""
    if token is None:
        return None
    position = CODEC.decode(token)
    value: object = position.value
    if sort in {MarketSort.PRICE_ASC, MarketSort.PRICE_DESC}:
        value = Decimal(position.value)
    elif sort is MarketSort.OFFERS_DESC or sort is MarketSort.STOCK_DESC:
        value = int(position.value)
    elif sort is MarketSort.UPDATED_DESC:
        value = datetime.fromisoformat(position.value)
    return (value, position.id)


def position_of(sort: MarketSort, row: Sequence[Any]) -> MarketPosition:
    """The cursor position of a market row."""
    if sort in {MarketSort.PRICE_ASC, MarketSort.PRICE_DESC}:
        value = str(row[7])
    elif sort is MarketSort.OFFERS_DESC:
        value = str(row[19])
    elif sort is MarketSort.STOCK_DESC:
        value = str(row[8])
    elif sort is MarketSort.UPDATED_DESC:
        value = row[11].isoformat()
    else:
        value = row[3]
    return MarketPosition(value=value, id=row[0])


def page_statement(
    statement: Select[Any], sort: MarketSort, token: str | None, limit: int
) -> Select[Any]:
    """The statement ordered and paged, one extra row for the next cursor."""
    return keyset_of(sort).page(statement, after_of(sort, token), limit)


def _column(value: object) -> ColumnElement[Any]:
    return cast("ColumnElement[Any]", value)
