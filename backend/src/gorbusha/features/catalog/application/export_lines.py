"""Which positions of the catalogue an export writes, and in which order.

The cabinet lists a line per offer: its own country, price, stock and SKU. The file repeats
that list, so the toolbar's price, stock and price list judge the offer, while the words,
the category and the number of offers judge the product.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from sqlalchemy import ColumnElement, or_

from gorbusha.core.db.search import search_condition, term_condition
from gorbusha.features.catalog.application.catalog_facts import CatalogRowFacts, OfferFacts
from gorbusha.features.catalog.application.catalog_query import (
    CatalogFilters,
    CatalogSort,
    StockFilter,
    product_term,
)
from gorbusha.features.catalog.infrastructure.records import ProductOffer


@dataclass(frozen=True, slots=True)
class ExportLine:
    """One position: the product and the offer the line is about."""

    row: CatalogRowFacts
    offer: OfferFacts


def product_filters(filters: CatalogFilters) -> CatalogFilters:
    """The part of the toolbar that picks products; the rest is asked of every offer."""
    return replace(filters, stock=StockFilter.ALL, min_price=None, max_price=None)


def offer_conditions(filters: CatalogFilters) -> list[ColumnElement[bool]]:
    """The part of the toolbar that picks the offers of the chosen products."""
    found: list[ColumnElement[bool]] = []
    if filters.query:
        found.append(
            search_condition(
                filters.query,
                lambda term: or_(product_term(term), term_condition(ProductOffer.sku, term)),
            )
        )
    if filters.offer_ids:
        found.append(ProductOffer.id.in_(filters.offer_ids))
    if filters.vendors:
        found.append(ProductOffer.vendor_id.in_(filters.vendors))
    if filters.price_list_id is not None:
        found.append(ProductOffer.price_list_id == filters.price_list_id)
    if filters.stock is StockFilter.IN:
        found.append(ProductOffer.stock > 0)
    elif filters.stock is StockFilter.OUT:
        found.append(or_(ProductOffer.stock == 0, ProductOffer.stock.is_(None)))
    if filters.min_price is not None:
        found.append(ProductOffer.price >= filters.min_price)
    if filters.max_price is not None:
        found.append(ProductOffer.price <= filters.max_price)
    return found


def export_lines(
    rows: Sequence[CatalogRowFacts],
    offers: Mapping[str, Sequence[OfferFacts]],
    sort: CatalogSort,
) -> tuple[ExportLine, ...]:
    """The positions in the toolbar's order; a price order compares the offers themselves."""
    lines = [ExportLine(row, offer) for row in rows for offer in offers.get(row.key, ())]
    if sort in {CatalogSort.PRICE_ASC, CatalogSort.PRICE_DESC}:
        lines.sort(key=lambda line: line.offer.price, reverse=sort is CatalogSort.PRICE_DESC)
    return tuple(lines)
