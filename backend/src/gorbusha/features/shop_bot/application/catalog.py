"""The showcase's catalogue: a supplier's listings or a store's own assortment."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from uuid import UUID

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.contracts.open import OPEN_CATALOG, OpenProduct, OpenProductFilter
from gorbusha.features.inventory.contracts.assortment import (
    STORE_ASSORTMENT,
    StorefrontCategory,
    StorefrontProduct,
)
from gorbusha.features.shop_bot.application.catalog_sorting import (
    decode_price_cursor,
    encode_price_cursor,
    price_key,
)
from gorbusha.features.shop_bot.application.families import (
    FamilyClassifier,
    details_from,
    family_of,
)
from gorbusha.features.shop_bot.application.search_plan import parse_search_plan
from gorbusha.features.shop_bot.application.search_rank import search_products
from gorbusha.features.shop_bot.domain.products import ShopProduct
from gorbusha.features.workspaces.contracts import AccountKind


@dataclass(frozen=True, slots=True)
class ShopPage:
    items: tuple[ShopProduct, ...]
    next_cursor: str | None


@dataclass(frozen=True, slots=True)
class CatalogQuery:
    kind: AccountKind
    category: str | None = None
    query: str = ""
    cursor: str | None = None
    limit: int = 8
    sort: str = ""
    # Только товары самой категории магазина, без вложенных.
    direct: bool = False


class ShopCatalog:
    """Reads only what a buyer may see; purchase price and markup stay behind."""

    def __init__(self, ports: PortDirectory, classifier: FamilyClassifier | None = None) -> None:
        self._ports = ports
        self._classifier = classifier

    async def page(self, account_id: UUID, request: CatalogQuery) -> ShopPage:
        if request.kind is AccountKind.SUPPLIER:
            if request.sort in {"asc", "desc"}:
                return await self._sorted_supplier(account_id, request)
            supplier_page = await self._ports.get(OPEN_CATALOG).products(
                account_id,
                request.kind.value,
                OpenProductFilter(
                    request.query or None,
                    None,
                    request.category,
                    request.limit,
                    request.cursor,
                ),
            )
            return ShopPage(
                tuple(_supplier(item) for item in supplier_page.items),
                supplier_page.next_cursor,
            )
        store_page = await self._ports.get(STORE_ASSORTMENT).storefront(
            account_id,
            query=request.query,
            category=request.category,
            direct=request.direct,
            sort=request.sort,
            cursor=request.cursor,
            limit=request.limit,
        )
        return ShopPage(
            tuple(_storefront(item) for item in store_page.items),
            store_page.next_cursor,
        )

    async def all_products(self, account_id: UUID, kind: AccountKind) -> tuple[ShopProduct, ...]:
        """Every product visible in the showcase, for the Excel export."""
        return await self._all(account_id, kind)

    async def _sorted_supplier(self, account_id: UUID, request: CatalogQuery) -> ShopPage:
        items = await self._all(account_id, request.kind)
        if request.category is not None:
            items = tuple(item for item in items if item.category == request.category)
        reverse = request.sort == "desc"
        ordered = sorted(items, key=price_key, reverse=reverse)
        after = decode_price_cursor(request.cursor)
        if after is not None:
            ordered = [
                item
                for item in ordered
                if (price_key(item) < after if reverse else price_key(item) > after)
            ]
        size = max(1, min(request.limit, 200))
        page = ordered[:size]
        next_cursor = encode_price_cursor(page[-1]) if len(ordered) > size and page else None
        return ShopPage(tuple(page), next_cursor)

    async def search(
        self,
        account_id: UUID,
        kind: AccountKind,
        query: str,
        *,
        limit: int = 8,
    ) -> ShopPage:
        """Interpret the phrase, then filter, rank and price-sort the visible catalogue."""
        plan = parse_search_plan(query)
        products = await self._all(account_id, kind)
        found = search_products(products, plan, limit=limit)
        return ShopPage(found, None)

    async def families(self, account_id: UUID, kind: AccountKind) -> tuple[str, ...]:
        """The model lines of the visible catalogue, in a stable Russian order."""
        items = await self._all(account_id, kind)
        families = await self._family_map(items)
        return tuple(sorted(set(families.values()), key=str.casefold))

    async def family_page(
        self,
        account_id: UUID,
        kind: AccountKind,
        family: str,
        *,
        sort: str = "",
        limit: int = 50,
    ) -> ShopPage:
        """Every visible variant of one model line, optionally by price."""
        items = await self._all(account_id, kind)
        families = await self._family_map(items)
        selected = [item for index, item in enumerate(items) if families[index] == family]
        if sort == "asc":
            selected.sort(key=lambda item: (item.price, item.name))
        elif sort == "desc":
            selected.sort(key=lambda item: (item.price, item.name), reverse=True)
        return ShopPage(tuple(selected[:limit]), None)

    async def _family_map(self, items: tuple[ShopProduct, ...]) -> dict[int, str]:
        if self._classifier is not None:
            return await self._classifier.families(items)
        return {index: family_of(item) for index, item in enumerate(items)}

    async def _all(self, account_id: UUID, kind: AccountKind) -> tuple[ShopProduct, ...]:
        """All visible goods, pages joined; only the catalogue's own limits bound the walk."""
        if kind is AccountKind.STORE:
            items = await self._ports.get(STORE_ASSORTMENT).all_products(account_id)
            return tuple(_storefront(item) for item in items)
        found: list[ShopProduct] = []
        cursor: str | None = None
        while True:
            page = await self.page(account_id, CatalogQuery(kind, None, "", cursor, 200))
            found.extend(page.items)
            cursor = page.next_cursor
            if cursor is None:
                return tuple(found)

    async def product(self, account_id: UUID, kind: AccountKind, ref: str) -> ShopProduct | None:
        if kind is AccountKind.SUPPLIER:
            try:
                product_id = UUID(ref)
            except ValueError:
                return None
            page = await self._ports.get(OPEN_CATALOG).products(
                account_id,
                kind.value,
                OpenProductFilter(product_id=product_id, limit=1),
            )
            return _supplier(page.items[0]) if page.items else None
        item = await self._ports.get(STORE_ASSORTMENT).by_ref(account_id, ref)
        if item is None:
            return None
        return _storefront(item)

    async def live(
        self, account_id: UUID, kind: AccountKind, refs: Sequence[str]
    ) -> dict[str, ShopProduct]:
        """The named goods that are on offer now, by reference; a store's come in one read."""
        wanted = set(refs)
        if kind is AccountKind.STORE:
            products = await self._all(account_id, kind)
            return {
                ref: item for item in products for ref in (item.ref, *item.aliases) if ref in wanted
            }
        found = {ref: await self.product(account_id, kind, ref) for ref in wanted}
        return {ref: item for ref, item in found.items() if item is not None}

    async def country_product(
        self,
        account_id: UUID,
        kind: AccountKind,
        ref: str,
        country: str,
    ) -> ShopProduct | None:
        """The same product from the chosen country, at that offer's price."""
        product = await self.product(account_id, kind, ref)
        if product is None or kind is not AccountKind.SUPPLIER:
            return product
        try:
            product_id = UUID(ref)
        except ValueError:
            return None
        offer = await self._ports.get(OPEN_CATALOG).offer(account_id, product_id, country)
        if offer is None:
            return None
        return replace(
            product,
            price=offer.price,
            currency=offer.currency,
            stock=offer.stock or 0,
            country=offer.country,
        )

    async def store_categories(self, account_id: UUID) -> tuple[StorefrontCategory, ...]:
        """The store's live category tree from /store/my-products."""
        return await self._ports.get(STORE_ASSORTMENT).categories(account_id)

    async def min_order(self, account_id: UUID, kind: AccountKind) -> int:
        """The supplier's minimum request total; a store has none."""
        if kind is not AccountKind.SUPPLIER:
            return 0
        catalog = self._ports.get(OPEN_CATALOG)
        cursor: str | None = None
        while True:
            suppliers, cursor = await catalog.suppliers(limit=200, cursor=cursor)
            for supplier in suppliers:
                if supplier.id == account_id:
                    return supplier.min_order or 0
            if cursor is None:
                return 0


def _storefront(item: StorefrontProduct) -> ShopProduct:
    details = details_from(item.name, "")
    return ShopProduct(
        ref=item.ref,
        name=item.name,
        sku=item.sku,
        brand="",
        category=item.category,
        price=item.price,
        stock=item.stock,
        currency="RUB",
        model="" if details.model == "Другое" else details.model,
        storage=details.storage,
        color=details.color,
        country=item.country,
        cost=item.cost,
        aliases=item.aliases,
    )


def _supplier(item: OpenProduct) -> ShopProduct:
    details = details_from(item.name, item.brand)
    return ShopProduct(
        ref=str(item.product_id),
        name=item.name,
        sku=item.sku or "",
        brand=item.brand,
        category=item.category,
        price=item.price,
        stock=item.stock or 0,
        currency=item.currency,
        model=details.model,
        storage=details.storage,
        color=details.color,
        country=item.country or "",
        countries=item.countries,
    )
