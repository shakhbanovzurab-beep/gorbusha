"""Filters, totals and the keyset page of the store assortment (G11.1)."""

import base64
import binascii
import json
from dataclasses import dataclass
from decimal import Decimal
from http import HTTPStatus

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.search import search_score
from gorbusha.features.inventory.domain.products import (
    AssortmentItem,
    assortment_order,
    own_units,
)

STOCK_FILTERS = frozenset({"all", "in", "out", "negative"})
ORIGINS = frozenset({"all", "own", "supply"})
MAX_LIMIT = 200
DEFAULT_LIMIT = 100


@dataclass(frozen=True, slots=True)
class AssortmentFilters:
    """Search, stock state and the keyset page."""

    query: str = ""
    stock: str = "all"
    category: str = ""
    # Полный набор категорий поддерева; пусто — сравнивать с `category` как раньше.
    category_keys: frozenset[str] = frozenset()
    uncategorized: bool = False
    # Свои товары или те, у которых есть единицы поставщика.
    origin: str = "all"
    limit: int = DEFAULT_LIMIT
    cursor: str | None = None


@dataclass(frozen=True, slots=True)
class AssortmentTotals:
    """The filtered assortment's size and the value of the units the store already has."""

    count: int
    units: int
    # Единицы поставщиков: их ещё не купили, поэтому в стоимость они не входят.
    supply_units: int
    purchase_value: Decimal
    retail_value: Decimal


@dataclass(frozen=True, slots=True)
class AssortmentPage:
    items: tuple[AssortmentItem, ...]
    next_cursor: str | None
    totals: AssortmentTotals
    total_count: int = 0


def _search_fields(item: AssortmentItem) -> list[str]:
    return [
        item.name,
        item.sku,
        item.supplier_name,
        item.category,
        item.memory,
        item.color,
        item.country,
    ]


def filter_items(
    items: tuple[AssortmentItem, ...], filters: AssortmentFilters
) -> list[AssortmentItem]:
    """The rows matching the text and the stock state, strongest matches first."""
    if filters.stock not in STOCK_FILTERS:
        raise AppError("store_product_stock_filter_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    if filters.origin not in ORIGINS:
        raise AppError("store_product_origin_filter_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    query = filters.query.strip()
    category = filters.category.strip().casefold()
    scope = filters.category_keys or (frozenset({category}) if category else frozenset())
    visible: list[AssortmentItem] = []
    for item in items:
        if not _in_scope(item, filters, category, scope) or not _in_stock(
            item.stock, filters.stock
        ):
            continue
        if query and not search_score(query, _search_fields(item)):
            continue
        visible.append(item)
    if query:
        visible.sort(key=lambda item: _relevance_key(item, query))
    return visible


def _in_scope(
    item: AssortmentItem, filters: AssortmentFilters, category: str, scope: frozenset[str]
) -> bool:
    if not _of_origin(item, filters.origin):
        return False
    if filters.uncategorized:
        return not item.category.strip()
    return not category or item.category.strip().casefold() in scope


def _of_origin(item: AssortmentItem, origin: str) -> bool:
    if origin == "own":
        return item.id is not None or item.product_id is not None
    if origin == "supply":
        return item.supply is not None and item.supply.broadcast
    return True


def _in_stock(stock: int, wanted: str) -> bool:
    if wanted == "in":
        return stock > 0
    if wanted == "out":
        return stock <= 0
    if wanted == "negative":
        return stock < 0
    return True


def totals_of(items: list[AssortmentItem]) -> AssortmentTotals:
    """The size and value of the filtered rows."""
    return AssortmentTotals(
        count=len(items),
        units=sum(own_units(item) for item in items),
        supply_units=sum(item.stock - own_units(item) for item in items),
        purchase_value=sum(
            ((item.purchase_price or Decimal("0")) * own_units(item) for item in items),
            Decimal("0"),
        ),
        retail_value=sum(
            ((item.retail_price or Decimal("0")) * own_units(item) for item in items),
            Decimal("0"),
        ),
    )


def page_of(
    items: list[AssortmentItem], filters: AssortmentFilters
) -> tuple[tuple[AssortmentItem, ...], str | None]:
    """The requested slice and the cursor of the next one."""
    limit = max(1, min(filters.limit, MAX_LIMIT))
    query = filters.query.strip()
    after = _decode_cursor(filters.cursor, ranked=bool(query))
    start = 0
    if after is not None:
        start = len(items)
        for index, item in enumerate(items):
            if _cursor_key(item, query) > after:
                start = index
                break
    page = items[start : start + limit]
    next_cursor = _encode_cursor(page[-1], query) if page and start + limit < len(items) else None
    return tuple(page), next_cursor


def _sort_key(item: AssortmentItem) -> tuple[str, str, str]:
    return assortment_order(item)


def _relevance_key(item: AssortmentItem, query: str) -> tuple[int, str, str, str]:
    return (-search_score(query, _search_fields(item)), *_sort_key(item))


def _cursor_key(
    item: AssortmentItem, query: str
) -> tuple[int, str, str, str] | tuple[str, str, str]:
    return _relevance_key(item, query) if query else _sort_key(item)


def _encode_cursor(item: AssortmentItem, query: str) -> str:
    raw = (
        json.dumps(_relevance_key(item, query), ensure_ascii=False)
        if query
        else "|".join(_sort_key(item))
    )
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _decode_cursor(
    value: str | None, *, ranked: bool
) -> tuple[int, str, str, str] | tuple[str, str, str] | None:
    if not value:
        return None
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)).decode()
        if ranked:
            parts = json.loads(raw)
            if (
                isinstance(parts, list)
                and len(parts) == 4
                and isinstance(parts[0], int)
                and all(isinstance(part, str) for part in parts[1:])
            ):
                return (parts[0], parts[1], parts[2], parts[3])
            raise ValueError
        name, sku, key = raw.split("|", 2)
        return name, sku, key
    except (UnicodeDecodeError, binascii.Error, ValueError, json.JSONDecodeError) as error:
        raise AppError("store_product_cursor_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
