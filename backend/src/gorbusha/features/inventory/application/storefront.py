"""The public projection of a store's assortment for the Telegram showcase."""

from decimal import Decimal
from uuid import UUID

from gorbusha.core.kernel.homes import Home
from gorbusha.core.search import SearchQuery, matches_tokens, parse_search
from gorbusha.features.inventory.application.assortment import (
    AssortmentFilters,
    page_of,
)
from gorbusha.features.inventory.application.products import StoreProducts
from gorbusha.features.inventory.contracts.assortment import (
    StorefrontPage,
    StorefrontProduct,
)
from gorbusha.features.inventory.domain.products import AssortmentItem


class StoreAssortmentReader:
    """Only items with a retail price and stock left are visible to a buyer."""

    def __init__(self, products: StoreProducts) -> None:
        self._products = products

    async def storefront(
        self,
        home: Home,
        org_id: UUID,
        *,
        query: str = "",
        cursor: str | None = None,
        limit: int = 50,
    ) -> StorefrontPage:
        items = _sellable(await self._products.assortment(home, org_id))
        search = parse_search(query)
        visible = [item for item in items if _matches(item, search)]
        filters = AssortmentFilters(query="", stock="all", limit=limit, cursor=cursor)
        page, next_cursor = page_of(visible, filters)
        return StorefrontPage(tuple(_product(item) for item in page), next_cursor)

    async def by_ref(self, home: Home, org_id: UUID, ref: str) -> StorefrontProduct | None:
        for item in _sellable(await self._products.assortment(home, org_id)):
            if _ref(item) == ref:
                return _product(item)
        return None

    async def categories(self, home: Home, org_id: UUID) -> tuple[str, ...]:
        items = _sellable(await self._products.assortment(home, org_id))
        return tuple(sorted({item.category for item in items if item.category.strip()}))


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
    return matches_tokens(f"{item.name} {item.sku} {item.supplier_name}", search.tokens)


def _ref(item: AssortmentItem) -> str:
    return str(item.product_id or item.id or "")


def _product(item: AssortmentItem) -> StorefrontProduct:
    return StorefrontProduct(
        ref=_ref(item),
        sku=item.sku,
        name=item.name,
        supplier_name=item.supplier_name,
        price=item.retail_price or Decimal("0"),
        stock=item.stock,
        category=item.category,
    )
