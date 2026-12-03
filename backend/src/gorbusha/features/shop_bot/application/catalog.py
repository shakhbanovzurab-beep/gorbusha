"""The showcase's catalogue: a supplier's listings or a store's own assortment."""

from dataclasses import dataclass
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
from gorbusha.features.inventory.contracts.assortment import STORE_ASSORTMENT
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

    def __init__(self, ports: PortDirectory) -> None:
        self._ports = ports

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
            tuple(
                ShopProduct(
                    ref=item.ref,
                    name=item.name,
                    sku=item.sku,
                    brand=item.supplier_name,
                    category=item.category,
                    price=item.price,
                    stock=item.stock,
                    currency="RUB",
                )
                for item in store_page.items
            ),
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
        return ShopProduct(
            ref=item.ref,
            name=item.name,
            sku=item.sku,
            brand=item.supplier_name,
            category=item.category,
            price=item.price,
            stock=item.stock,
            currency="RUB",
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


def _supplier(item: OpenProduct) -> ShopProduct:
    return ShopProduct(
        ref=str(item.product_id),
        name=item.name,
        sku=item.sku or "",
        brand=item.brand,
        category=item.category,
        price=item.price,
        stock=item.stock or 0,
        currency=item.currency,
    )
