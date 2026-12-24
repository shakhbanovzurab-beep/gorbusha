"""The public projection of a store's assortment for the Telegram showcase."""

import base64
import binascii
import json
from decimal import Decimal, InvalidOperation
from uuid import NAMESPACE_URL, UUID, uuid5

from gorbusha.core.search import SearchQuery, parse_search, search_score
from gorbusha.features.inventory.application.assortment import MAX_LIMIT, AssortmentFilters, page_of
from gorbusha.features.inventory.application.categories import StoreCategories
from gorbusha.features.inventory.application.category_tree import CategoryNode, subtree_keys
from gorbusha.features.inventory.application.price_changes import cost_basis
from gorbusha.features.inventory.application.products import StoreProducts
from gorbusha.features.inventory.contracts.assortment import (
    StorefrontCategory,
    StorefrontPage,
    StorefrontProduct,
)
from gorbusha.features.inventory.domain.products import AssortmentItem


class StoreAssortmentReader:
    """Only items with a retail price and stock left are visible to a buyer."""

    def __init__(self, products: StoreProducts, categories: StoreCategories | None = None) -> None:
        self._products = products
        self._categories = categories

    async def storefront(  # noqa: PLR0913 — every storefront filter is named
        self,
        org_id: UUID,
        *,
        query: str = "",
        category: str | None = None,
        direct: bool = False,
        sort: str = "",
        cursor: str | None = None,
        limit: int = 50,
    ) -> StorefrontPage:
        items = _sellable(await self._products.assortment(org_id))
        search = parse_search(query)
        scope: frozenset[str] | None = None
        if category and category.strip() and not direct and self._categories is not None:
            facts = await self._categories.list(org_id)
            nodes = tuple(CategoryNode(item.id, item.name, item.parent_id) for item in facts)
            scope = subtree_keys(nodes, category)
        visible = [
            item for item in items if _matches(item, search) and _in_category(item, category, scope)
        ]
        if sort in {"asc", "desc"}:
            page, next_cursor = _price_page(visible, sort, limit, cursor)
        else:
            filters = AssortmentFilters(query="", stock="all", limit=limit, cursor=cursor)
            page, next_cursor = page_of(visible, filters)
        return StorefrontPage(tuple(_product(item) for item in page), next_cursor)

    async def all_products(self, org_id: UUID) -> tuple[StorefrontProduct, ...]:
        return tuple(_product(item) for item in _sellable(await self._products.assortment(org_id)))

    async def by_ref(self, org_id: UUID, ref: str) -> StorefrontProduct | None:
        for item in _sellable(await self._products.assortment(org_id)):
            if ref == _ref(item) or ref in _aliases(item):
                return _product(item)
        return None

    async def categories(self, org_id: UUID) -> tuple[StorefrontCategory, ...]:
        if self._categories is not None:
            return tuple(
                StorefrontCategory(item.id, item.name, item.parent_id)
                for item in await self._categories.list(org_id)
            )
        items = _sellable(await self._products.assortment(org_id))
        return tuple(
            StorefrontCategory(_fallback_category_id(org_id, name), name, None)
            for name in sorted({item.category.strip() for item in items if item.category.strip()})
        )


def _fallback_category_id(org_id: UUID, name: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"gorbusha:store-category:{org_id}:{name.casefold()}")


def _price_page(
    items: list[AssortmentItem], sort: str, limit: int, cursor: str | None
) -> tuple[tuple[AssortmentItem, ...], str | None]:
    size = max(1, min(limit, MAX_LIMIT))
    reverse = sort == "desc"
    ordered = sorted(items, key=_price_key, reverse=reverse)
    after = _decode_price_cursor(cursor)
    if after is not None:
        ordered = [
            item
            for item in ordered
            if item.retail_price is not None
            and (_price_key(item) < after if reverse else _price_key(item) > after)
        ]
    page = ordered[:size]
    next_cursor = _encode_price_cursor(page[-1]) if len(ordered) > size and page else None
    return tuple(page), next_cursor


def _price_key(item: AssortmentItem) -> tuple[Decimal, str, str, str]:
    return (
        item.retail_price or Decimal("0"),
        item.name.casefold(),
        item.sku.casefold(),
        _ref(item),
    )


def _encode_price_cursor(item: AssortmentItem) -> str:
    price, name, sku, ref = _price_key(item)
    raw = json.dumps([str(price), name, sku, ref], ensure_ascii=False)
    return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")


def _decode_price_cursor(value: str | None) -> tuple[Decimal, str, str, str] | None:
    if not value:
        return None
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)).decode()
        parsed = json.loads(raw)
        if not isinstance(parsed, list) or len(parsed) != 4:
            return None
        if not all(isinstance(part, str) for part in parsed):
            return None
        return Decimal(parsed[0]), parsed[1], parsed[2], parsed[3]
    except ValueError, InvalidOperation, binascii.Error:
        return None


def _sellable(items: tuple[AssortmentItem, ...]) -> tuple[AssortmentItem, ...]:
    return tuple(item for item in items if item.retail_price is not None and item.stock > 0)


def _matches(item: AssortmentItem, search: SearchQuery) -> bool:
    price = item.retail_price
    if price is None:
        return False
    if search.min_price is not None and price < search.min_price:
        return False
    if search.max_price is not None and price > search.max_price:
        return False
    if search.empty:
        return True
    return search_score(" ".join(search.tokens), [item.name, item.sku, item.category]) > 0


def _in_category(
    item: AssortmentItem, category: str | None, scope: frozenset[str] | None = None
) -> bool:
    if category is None:
        return True
    key = category.strip().casefold()
    if not key:
        return not item.category.strip()
    return item.category.strip().casefold() in (scope or {key})


def _ref(item: AssortmentItem) -> str:
    """A position met with the suppliers' goods keeps one reference whoever supplies it."""
    return str(item.product_id or item.id or "") if item.supply is None else item.supply.sku


def _aliases(item: AssortmentItem) -> tuple[str, ...]:
    """The references the good had while its parts stood apart."""
    if item.supply is None:
        return ()
    return tuple(str(ref) for ref in (*item.supply.products, *item.supply.rows))


def _product(item: AssortmentItem) -> StorefrontProduct:
    return StorefrontProduct(
        ref=_ref(item),
        sku=item.sku,
        name=item.name,
        category=item.category,
        price=item.retail_price or Decimal("0"),
        stock=item.stock,
        cost=cost_basis(item) or Decimal("0"),
        country=item.country,
        aliases=_aliases(item),
    )
