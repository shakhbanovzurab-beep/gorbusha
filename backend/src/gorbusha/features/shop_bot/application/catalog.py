"""The showcase's catalogue: a supplier's listings or a store's own assortment."""

from dataclasses import dataclass, replace
from decimal import Decimal
from uuid import UUID

from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.search import parse_search
from gorbusha.features.catalog.contracts.open import (
    OPEN_CATALOG,
    OpenProduct,
    OpenProductFilter,
)
from gorbusha.features.inventory.contracts.assortment import STORE_ASSORTMENT, StorefrontProduct
from gorbusha.features.shop_bot.application.families import (
    FamilyClassifier,
    details_from,
    family_of,
)
from gorbusha.features.workspaces.contracts import AccountKind

CATEGORY_LABELS = {
    "accessories": "Аксессуары",
    "audio": "Аудио",
    "desktops": "Настольные компьютеры",
    "glasses": "Очки",
    "laptops": "Ноутбуки",
    "phones": "Смартфоны",
    "smart_home": "Умный дом",
    "tablets": "Планшеты",
    "vr": "VR и AR",
    "wearables": "Носимые устройства",
}


def category_label(value: str) -> str:
    """The Russian name of a catalogue category; an unknown slug stays as it is."""
    slug = value.strip().casefold()
    return CATEGORY_LABELS.get(slug, value)


@dataclass(frozen=True, slots=True)
class ShopProduct:
    ref: str
    name: str
    sku: str
    brand: str
    category: str
    price: Decimal
    stock: int
    currency: str
    model: str = ""
    storage: str = ""
    color: str = ""
    country: str = ""
    countries: tuple[str, ...] = ()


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


class ShopCatalog:
    """Reads only what a buyer may see; purchase price and markup stay behind."""

    def __init__(self, ports: PortDirectory, classifier: FamilyClassifier | None = None) -> None:
        self._ports = ports
        self._classifier = classifier

    async def page(self, home: Home, account_id: UUID, request: CatalogQuery) -> ShopPage:
        if request.kind is AccountKind.SUPPLIER:
            supplier_page = await self._ports.get(OPEN_CATALOG).products(
                home,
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
            home,
            account_id,
            query=request.query,
            cursor=request.cursor,
            limit=request.limit,
        )
        return ShopPage(
            tuple(_storefront(item) for item in store_page.items),
            store_page.next_cursor,
        )

    async def search(
        self,
        home: Home,
        account_id: UUID,
        kind: AccountKind,
        query: str,
        *,
        limit: int = 8,
    ) -> ShopPage:
        """Find by every word first, then by each word — a wider net for AI and search."""
        page = await self.page(home, account_id, CatalogQuery(kind, None, query, None, limit))
        if page.items:
            return page
        tokens = parse_search(query).tokens
        if len(tokens) <= 1:
            return page
        found: dict[str, ShopProduct] = {}
        for token in tokens:
            partial = await self.page(
                home, account_id, CatalogQuery(kind, None, token, None, limit)
            )
            for item in partial.items:
                found.setdefault(item.ref, item)
                if len(found) >= limit:
                    return ShopPage(tuple(found.values()), None)
        return ShopPage(tuple(found.values()), None) if found else page

    async def families(self, home: Home, account_id: UUID, kind: AccountKind) -> tuple[str, ...]:
        """The model lines of the visible catalogue, in a stable Russian order."""
        items = await self._all(home, account_id, kind)
        families = await self._family_map(items)
        return tuple(sorted(set(families.values()), key=str.casefold))

    async def family_page(  # noqa: PLR0913 — the page keeps its own filters
        self,
        home: Home,
        account_id: UUID,
        kind: AccountKind,
        family: str,
        *,
        sort: str = "",
        limit: int = 50,
    ) -> ShopPage:
        """Every visible variant of one model line, optionally by price."""
        items = await self._all(home, account_id, kind)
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

    async def _all(
        self, home: Home, account_id: UUID, kind: AccountKind
    ) -> tuple[ShopProduct, ...]:
        """All visible goods, pages joined; only the catalogue's own limits bound the walk."""
        found: list[ShopProduct] = []
        cursor: str | None = None
        while True:
            page = await self.page(home, account_id, CatalogQuery(kind, None, "", cursor, 200))
            found.extend(page.items)
            cursor = page.next_cursor
            if cursor is None:
                return tuple(found)

    async def product(
        self, home: Home, account_id: UUID, kind: AccountKind, ref: str
    ) -> ShopProduct | None:
        if kind is AccountKind.SUPPLIER:
            try:
                product_id = UUID(ref)
            except ValueError:
                return None
            page = await self._ports.get(OPEN_CATALOG).products(
                home,
                account_id,
                kind.value,
                OpenProductFilter(product_id=product_id, limit=1),
            )
            return _supplier(page.items[0]) if page.items else None
        item = await self._ports.get(STORE_ASSORTMENT).by_ref(home, account_id, ref)
        if item is None:
            return None
        return _storefront(item)

    async def country_product(
        self,
        home: Home,
        account_id: UUID,
        kind: AccountKind,
        ref: str,
        country: str,
    ) -> ShopProduct | None:
        """The same product from the chosen country, at that offer's price."""
        product = await self.product(home, account_id, kind, ref)
        if product is None or kind is not AccountKind.SUPPLIER:
            return product
        try:
            product_id = UUID(ref)
        except ValueError:
            return None
        offer = await self._ports.get(OPEN_CATALOG).offer(home, account_id, product_id, country)
        if offer is None:
            return None
        return replace(
            product,
            price=offer.price,
            currency=offer.currency,
            stock=offer.stock or 0,
            country=offer.country,
        )

    async def categories(self, home: Home, account_id: UUID, kind: AccountKind) -> tuple[str, ...]:
        if kind is not AccountKind.SUPPLIER:
            return await self._ports.get(STORE_ASSORTMENT).categories(home, account_id)
        return await self._ports.get(OPEN_CATALOG).categories(home, account_id)

    async def min_order(self, home: Home, account_id: UUID, kind: AccountKind) -> int:
        """The supplier's minimum request total; a store has none."""
        if kind is not AccountKind.SUPPLIER:
            return 0
        catalog = self._ports.get(OPEN_CATALOG)
        cursor: str | None = None
        while True:
            suppliers, cursor = await catalog.suppliers(home, limit=200, cursor=cursor)
            for supplier in suppliers:
                if supplier.id == account_id:
                    return supplier.min_order or 0
            if cursor is None:
                return 0


def _storefront(item: StorefrontProduct) -> ShopProduct:
    details = details_from(item.name, item.supplier_name)
    return ShopProduct(
        ref=item.ref,
        name=item.name,
        sku=item.sku,
        brand=item.supplier_name,
        category=item.category,
        price=item.price,
        stock=item.stock,
        currency="RUB",
        model=details.model,
        storage=details.storage,
        color=details.color,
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
