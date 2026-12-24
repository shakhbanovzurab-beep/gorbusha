"""What the supplier catalogue lists and in which order (G1.3).

The filter is a part of the statement, so the index and the account predicate run with the
read. The cursor is the last row's sort value plus its id; every sort has its own key and
direction, and the id keeps the order total.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, cast
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import ColumnElement, Select, exists, func, or_, select

from gorbusha.core.db.search import search_condition, term_condition
from gorbusha.core.pagination.cursor import CursorCodec
from gorbusha.core.pagination.keyset import Keyset
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.catalog.infrastructure.records import CatalogProduct, ProductOffer


class StockFilter(StrEnum):
    """Which stock levels the catalogue shows."""

    ALL = "all"
    IN = "in"
    OUT = "out"


class CatalogSort(StrEnum):
    """The order of the supplier's catalogue."""

    NAME = "name"
    PRICE_ASC = "price-asc"
    PRICE_DESC = "price-desc"
    MARGIN_DESC = "margin-desc"
    OFFERS_DESC = "offers-desc"
    UPDATED_DESC = "updated-desc"


@dataclass(frozen=True, slots=True)
class CatalogFilters:
    """Everything the catalogue toolbar narrows down."""

    query: str | None = None
    categories: tuple[str, ...] = ()
    vendors: tuple[UUID, ...] = ()
    stock: StockFilter = StockFilter.ALL
    min_price: Decimal | None = None
    max_price: Decimal | None = None
    min_offers: int = 1
    price_list_id: UUID | None = None
    key: str | None = None
    keys: tuple[str, ...] = ()
    offer_ids: tuple[UUID, ...] = ()
    sort: CatalogSort = CatalogSort.NAME


class CatalogPosition(BaseModel):
    """The last row's sort value and id; unused fields stay null for another sort."""

    value: str
    id: UUID


CODEC: CursorCodec[CatalogPosition] = CursorCodec("catalog.products", CatalogPosition)


def offer_count(org_id: UUID) -> ColumnElement[int]:
    """The correlated count of the product's offers; used by the list and its sort."""
    return (
        select(func.count(ProductOffer.id))
        .where(ProductOffer.org_id == org_id, ProductOffer.product_id == CatalogProduct.id)
        .correlate(CatalogProduct)
        .scalar_subquery()
    )


def overlap_vendors(org_id: UUID) -> ColumnElement[int]:
    """How many distinct vendors offer the product in the same place (country/category).

    Two offers of one price list for different countries are not an overlap; two vendors in
    the same country are. The count is the busiest place of the product.
    """
    per_place = (
        select(func.count(func.distinct(ProductOffer.vendor_id)).label("vendors"))
        .where(ProductOffer.org_id == org_id, ProductOffer.product_id == CatalogProduct.id)
        .group_by(ProductOffer.place_kind, ProductOffer.place_code, ProductOffer.place_emoji)
        .correlate(CatalogProduct)
        .subquery("per_place")
    )
    return select(func.coalesce(func.max(per_place.c.vendors), 0)).scalar_subquery()


def product_term(term: str) -> ColumnElement[bool]:
    """Whether the product itself, not one of its offers, has this word."""
    return or_(
        term_condition(CatalogProduct.name, term),
        term_condition(CatalogProduct.brand, term),
        term_condition(CatalogProduct.category, term),
    )


def filters_of(
    filters: CatalogFilters, org_id: UUID, count: ColumnElement[int]
) -> list[ColumnElement[bool]]:
    """The predicates of the account and the toolbar, for the list and its totals."""
    found: list[ColumnElement[bool]] = [CatalogProduct.org_id == org_id]
    if filters.query:

        def match_term(term: str) -> ColumnElement[bool]:
            sku = exists(
                select(ProductOffer.id).where(
                    ProductOffer.org_id == org_id,
                    ProductOffer.product_id == CatalogProduct.id,
                    term_condition(ProductOffer.sku, term),
                )
            )
            return or_(product_term(term), sku)

        found.append(search_condition(filters.query, match_term))
    found.extend(_toolbar(filters, org_id, count))
    return found


def _toolbar(
    filters: CatalogFilters, org_id: UUID, count: ColumnElement[int]
) -> list[ColumnElement[bool]]:
    found: list[ColumnElement[bool]] = []
    if filters.categories:
        found.append(CatalogProduct.category.in_(filters.categories))
    if filters.vendors:
        found.append(
            exists(
                select(ProductOffer.id).where(
                    ProductOffer.org_id == org_id,
                    ProductOffer.product_id == CatalogProduct.id,
                    ProductOffer.vendor_id.in_(filters.vendors),
                )
            )
        )
    if filters.stock is StockFilter.IN:
        found.append(MarketListing.stock > 0)
    elif filters.stock is StockFilter.OUT:
        found.append(or_(MarketListing.stock == 0, MarketListing.stock.is_(None)))
    if filters.min_price is not None:
        found.append(MarketListing.purchase_price >= filters.min_price)
    if filters.max_price is not None:
        found.append(MarketListing.purchase_price <= filters.max_price)
    if filters.min_offers > 0:
        found.append(count >= filters.min_offers)
    found.extend(_identity(filters, org_id))
    return found


def _identity(filters: CatalogFilters, org_id: UUID) -> list[ColumnElement[bool]]:
    found: list[ColumnElement[bool]] = []
    if filters.key is not None:
        found.append(CatalogProduct.key == filters.key)
    if filters.keys:
        found.append(CatalogProduct.key.in_(filters.keys))
    if filters.price_list_id is not None:
        found.append(
            exists(
                select(ProductOffer.id).where(
                    ProductOffer.org_id == org_id,
                    ProductOffer.product_id == CatalogProduct.id,
                    ProductOffer.price_list_id == filters.price_list_id,
                )
            )
        )
    return found


def keyset_of(sort: CatalogSort, count: ColumnElement[int]) -> Keyset:
    """The sort key and direction of the requested order."""
    if sort is CatalogSort.PRICE_ASC:
        return Keyset((_column(MarketListing.purchase_price), _column(MarketListing.id)))
    if sort is CatalogSort.PRICE_DESC:
        return Keyset(
            (_column(MarketListing.purchase_price), _column(MarketListing.id)),
            descending=True,
        )
    if sort is CatalogSort.MARGIN_DESC:
        return Keyset(
            (
                _column(MarketListing.sale_price - MarketListing.purchase_price),
                _column(MarketListing.id),
            ),
            descending=True,
        )
    if sort is CatalogSort.OFFERS_DESC:
        return Keyset((count, _column(MarketListing.id)), descending=True)
    if sort is CatalogSort.UPDATED_DESC:
        return Keyset(
            (_column(MarketListing.updated_at), _column(MarketListing.id)),
            descending=True,
        )
    return Keyset((_column(CatalogProduct.name), _column(CatalogProduct.id)))


def _column(value: object) -> ColumnElement[Any]:
    """An ORM column as the keyset's element; SQLAlchemy's types stay the same at runtime."""
    return cast("ColumnElement[Any]", value)


def after_of(sort: CatalogSort, token: str | None) -> tuple[object, ...] | None:
    """The cursor's key values, typed for this sort."""
    if token is None:
        return None
    position = CODEC.decode(token)
    value: object = position.value
    if sort in {CatalogSort.PRICE_ASC, CatalogSort.PRICE_DESC} or sort is CatalogSort.MARGIN_DESC:
        value = Decimal(position.value)
    elif sort is CatalogSort.OFFERS_DESC:
        value = int(position.value)
    elif sort is CatalogSort.UPDATED_DESC:
        value = datetime.fromisoformat(position.value)
    return (value, position.id)


def position_of(sort: CatalogSort, row: Sequence[Any]) -> CatalogPosition:
    """The cursor position of a row under the requested sort."""
    product, listing = row[0], row[1]
    if sort is CatalogSort.PRICE_ASC or sort is CatalogSort.PRICE_DESC:
        value = str(listing.purchase_price)
    elif sort is CatalogSort.MARGIN_DESC:
        value = str(listing.sale_price - listing.purchase_price)
    elif sort is CatalogSort.OFFERS_DESC:
        value = str(row[4])
    elif sort is CatalogSort.UPDATED_DESC:
        value = listing.updated_at.isoformat()
    else:
        value = product.name
    return CatalogPosition(value=value, id=listing.id)


def page_statement(
    statement: Select[Any],
    sort: CatalogSort,
    token: str | None,
    limit: int,
    count: ColumnElement[int],
) -> Select[Any]:
    """The statement ordered and paged; `limit + 1` rows reveal a next page."""
    return keyset_of(sort, count).page(statement, after_of(sort, token), limit)
