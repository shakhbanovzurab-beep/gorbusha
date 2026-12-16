"""The public projection of a store's assortment for the Telegram showcase."""

from decimal import Decimal
from uuid import NAMESPACE_URL, UUID, uuid5

from gorbusha.core.search import SearchQuery, matches_tokens, parse_search
from gorbusha.features.inventory.application.assortment import AssortmentFilters, page_of
from gorbusha.features.inventory.application.categories import StoreCategories
from gorbusha.features.inventory.application.category_tree import CategoryNode, subtree_keys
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

    async def storefront(
        self,
        org_id: UUID,
        *,
        query: str = "",
        category: str | None = None,
        cursor: str | None = None,
        limit: int = 50,
    ) -> StorefrontPage:
        items = _sellable(await self._products.assortment(org_id))
        search = parse_search(query)
        scope: frozenset[str] | None = None
        if category and category.strip() and self._categories is not None:
            facts = await self._categories.list(org_id)
            nodes = tuple(CategoryNode(item.id, item.name, item.parent_id) for item in facts)
            scope = subtree_keys(nodes, category)
        visible = [
            item for item in items if _matches(item, search) and _in_category(item, category, scope)
        ]
        filters = AssortmentFilters(query="", stock="all", limit=limit, cursor=cursor)
        page, next_cursor = page_of(visible, filters)
        return StorefrontPage(tuple(_product(item) for item in page), next_cursor)

    async def by_ref(self, org_id: UUID, ref: str) -> StorefrontProduct | None:
        for item in _sellable(await self._products.assortment(org_id)):
            if _ref(item) == ref:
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
    return matches_tokens(f"{item.name} {item.sku}", search.tokens)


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
    return str(item.product_id or item.id or "")


def _product(item: AssortmentItem) -> StorefrontProduct:
    return StorefrontProduct(
        ref=_ref(item),
        sku=item.sku,
        name=item.name,
        category=item.category,
        price=item.retail_price or Decimal("0"),
        stock=item.stock,
        cost=item.purchase_price or Decimal("0"),
    )
