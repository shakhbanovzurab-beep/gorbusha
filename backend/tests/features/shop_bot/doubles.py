"""Test doubles for the showcase: senders, storefronts and supplier listings."""

import uuid
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from decimal import Decimal

from gorbusha.features.catalog.contracts.open import (
    OpenProduct,
    OpenProductFilter,
    OpenProductPage,
    OpenSupplier,
)
from gorbusha.features.inventory.contracts.assortment import (
    StorefrontCategory,
    StorefrontPage,
    StorefrontProduct,
)
from gorbusha.features.sales.contracts.prices import ProductPriceChange
from gorbusha.features.shop_bot.application.store_categories import subtree_names
from gorbusha.features.shop_bot.contracts.bot import BotDocument, BotKeyboard, BotTarget, BotUser

MANAGER_CHAT = 999_000_001
PRODUCT = StorefrontProduct("p1", "A-1", "Phone", "phones", Decimal("1000"), 5, Decimal("700"))


@dataclass(frozen=True, slots=True)
class Step:
    chat_id: int
    user: BotUser
    update_id: int
    text: str | None = None
    phone: str | None = None
    callback: str | None = None
    message_id: int | None = None
    bot_username: str | None = "shop_bot"
    document: BotDocument | None = None


class Sender:
    """Collects every message, edit, answer and keyboard the handler emits."""

    def __init__(self) -> None:
        self.sent: list[tuple[int, str]] = []
        self.edited: list[tuple[int, str]] = []
        self.answered: list[str] = []
        self.keyboards: list[BotKeyboard] = []
        self.menu_syncs: list[uuid.UUID] = []
        self.documents: list[tuple[BotTarget, str, bytes, str]] = []
        self.downloads: dict[str, bytes] = {}
        self.deleted: list[tuple[BotTarget, int]] = []

    async def send(self, target: BotTarget, text: str, keyboard: BotKeyboard = ()) -> int | None:
        self.sent.append((target.chat_id, text))
        self.keyboards.append(keyboard)
        return len(self.sent)

    async def notify(self, target: BotTarget, text: str) -> None:
        self.sent.append((target.chat_id, text))

    async def edit(
        self, target: BotTarget, message_id: int, text: str, keyboard: BotKeyboard = ()
    ) -> None:
        del target, message_id
        self.edited.append((0, text))
        self.keyboards.append(keyboard)

    async def answer(self, target: BotTarget, callback_id: str, text: str | None = None) -> None:
        del target, text
        self.answered.append(callback_id)

    async def delete(self, target: BotTarget, message_id: int) -> None:
        self.deleted.append((target, message_id))

    async def sync_menu(self, account_id: uuid.UUID) -> None:
        self.menu_syncs.append(account_id)

    async def send_document(
        self, target: BotTarget, filename: str, content: bytes, caption: str = ""
    ) -> bool:
        self.documents.append((target, filename, content, caption))
        return True

    async def download_document(self, account_id: uuid.UUID, file_id: str) -> bytes | None:
        del account_id
        return self.downloads.get(file_id)


def _offset(cursor: str | None) -> int:
    try:
        value = int(cursor or "0")
    except ValueError:
        return 0
    return max(0, value)


def test_category(value: str | StorefrontCategory) -> StorefrontCategory:
    if isinstance(value, StorefrontCategory):
        return value
    return StorefrontCategory(uuid.uuid5(uuid.NAMESPACE_URL, f"shop-bot-test:{value}"), value, None)


class Assortment:
    """A storefront whose products and categories the test may change."""

    def __init__(
        self,
        products: tuple[StorefrontProduct, ...] = (PRODUCT,),
        categories: tuple[str | StorefrontCategory, ...] = ("phones",),
    ) -> None:
        self.products = products
        self.store_categories = tuple(test_category(item) for item in categories)

    def set_stock(self, ref: str, stock: int) -> None:
        self.products = tuple(
            replace(item, stock=stock) if item.ref == ref else item for item in self.products
        )

    def set_categories(self, categories: tuple[str | StorefrontCategory, ...]) -> None:
        self.store_categories = tuple(test_category(item) for item in categories)

    async def storefront(  # noqa: PLR0913 — mirrors the storefront filter contract
        self,
        org_id: object,
        *,
        query: str = "",
        category: str | None = None,
        direct: bool = False,
        sort: str = "",
        cursor: str | None = None,
        limit: int = 50,
    ) -> StorefrontPage:
        del org_id
        found = list(self.products)
        if category is not None:
            key = category.strip().casefold()
            scope = frozenset({key}) if direct else subtree_names(self.store_categories, category)
            found = [item for item in found if item.category.strip().casefold() in scope]
        tokens = query.casefold().split()
        if tokens:
            found = [
                item
                for item in found
                if all(token in f"{item.name} {item.sku}".casefold() for token in tokens)
            ]
        if sort in {"asc", "desc"}:
            found.sort(key=lambda item: (item.price, item.name.casefold()), reverse=sort == "desc")
        start = _offset(cursor)
        end = start + limit
        next_cursor = str(end) if end < len(found) else None
        return StorefrontPage(tuple(found[start:end]), next_cursor)

    async def all_products(self, org_id: object) -> tuple[StorefrontProduct, ...]:
        del org_id
        return self.products

    async def current(self, session: object, org_id: object) -> tuple[ProductPriceChange, ...]:
        """The same goods as the store's prices inside a transaction."""
        del session, org_id
        return tuple(ProductPriceChange(item.sku, item.cost, item.price) for item in self.products)

    async def by_ref(self, org_id: object, ref: str) -> StorefrontProduct | None:
        del org_id
        return next((item for item in self.products if item.ref == ref), None)

    async def categories(self, org_id: object) -> tuple[StorefrontCategory, ...]:
        del org_id
        return self.store_categories


class SupplierCatalog:
    """A supplier's published listings and categories, including its own name."""

    def __init__(
        self,
        account_id: uuid.UUID,
        products: tuple[OpenProduct, ...] = (),
        categories: tuple[str, ...] = ("phones",),
    ) -> None:
        self.account_id = account_id
        self.listings = products
        self.categories_found = categories

    async def products(
        self, org_id: object, kind: str, filters: OpenProductFilter
    ) -> OpenProductPage:
        del org_id, kind
        items = list(self.listings)
        if filters.product_id is not None:
            items = [item for item in items if item.product_id == filters.product_id]
        if filters.category is not None:
            items = [item for item in items if item.category == filters.category]
        if filters.query:
            tokens = filters.query.casefold().split()
            items = [
                item
                for item in items
                if all(token in f"{item.name} {item.sku}".casefold() for token in tokens)
            ]
        start = _offset(filters.cursor)
        end = start + filters.limit
        next_cursor = str(end) if end < len(items) else None
        return OpenProductPage(tuple(items[start:end]), next_cursor)

    async def categories(self, org_id: object) -> tuple[str, ...]:
        del org_id
        return self.categories_found

    async def suppliers(
        self, *, limit: int = 50, cursor: str | None = None
    ) -> tuple[tuple[OpenSupplier, ...], str | None]:
        del limit, cursor
        return (
            (OpenSupplier(self.account_id, "Секретный поставщик", "Москва", None, 0),),
            None,
        )


def supplier_product(
    account: uuid.UUID,
    *,
    name: str = "Apple iPhone 16 128Gb Black",
    brand: str = "Apple",
    stock: int = 5,
) -> OpenProduct:
    """One supplier listing whose supplier name must never reach the buyer."""
    return OpenProduct(
        product_id=uuid.uuid4(),
        sku="A-1",
        name=name,
        brand=brand,
        price=Decimal("1000"),
        currency="RUB",
        stock=stock,
        supplier_id=account,
        supplier_name="Секретный поставщик",
        updated_at=datetime.now(UTC),
        category="phones",
    )
