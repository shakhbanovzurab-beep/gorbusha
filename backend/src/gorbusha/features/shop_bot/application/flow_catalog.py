"""Catalogue navigation of the showcase."""

from gorbusha.features.shop_bot.application.carts import Carts
from gorbusha.features.shop_bot.application.catalog import (
    CatalogQuery,
    ShopCatalog,
    category_label,
)
from gorbusha.features.shop_bot.application.context import Turn
from gorbusha.features.shop_bot.application.favorites import Favorites
from gorbusha.features.shop_bot.application.reply import notify, reply
from gorbusha.features.shop_bot.application.screens import (
    catalog_page,
    product_card,
)
from gorbusha.features.shop_bot.application.screens import (
    categories as categories_screen,
)
from gorbusha.features.shop_bot.application.sessions import ShopSessions

PAGE = 8


class CatalogFlow:
    """Categories, pages, a product card and adding to the basket."""

    def __init__(
        self, catalog: ShopCatalog, carts: Carts, favorites: Favorites, sessions: ShopSessions
    ) -> None:
        self._catalog = catalog
        self._carts = carts
        self._favorites = favorites
        self._sessions = sessions

    async def catalog(self, turn: Turn, data: str) -> None:
        del data
        await self._sessions.clear(turn.home, turn.account_id, turn.update.user.id)
        await self.categories(turn, "")

    async def categories(self, turn: Turn, data: str) -> None:
        del data
        items = await self._catalog.categories(turn.home, turn.account_id, turn.kind)
        text, keyboard = categories_screen(items)
        await reply(turn, text, keyboard)

    async def all(self, turn: Turn, data: str) -> None:
        del data
        await self._show(turn, None, None)

    async def category(self, turn: Turn, data: str) -> None:
        try:
            index = int(data[4:])
        except ValueError:
            index = -1
        items = await self._catalog.categories(turn.home, turn.account_id, turn.kind)
        chosen = items[index] if 0 <= index < len(items) else None
        await self._show(turn, chosen, None)

    async def next(self, turn: Turn, data: str) -> None:
        del data
        session = await self._sessions.get(turn.home, turn.account_id, turn.update.user.id)
        payload = {} if session is None else session.payload
        await self._show(
            turn,
            str(payload.get("category") or "") or None,
            str(payload.get("cursor") or "") or None,
        )

    async def product(self, turn: Turn, data: str) -> None:
        product = await self._catalog.product(turn.home, turn.account_id, turn.kind, data[2:])
        if product is None:
            await notify(turn, "Товар не найден.")
            return
        favorite = await self._favorites.has(
            turn.home, turn.account_id, turn.customer.id, product.ref
        )
        text, keyboard = product_card(product, favorite=favorite)
        await reply(turn, text, keyboard)

    async def add(self, turn: Turn, data: str) -> None:
        product = await self._catalog.product(turn.home, turn.account_id, turn.kind, data[4:])
        if product is not None:
            await self._carts.add(turn.home, turn.account_id, turn.customer.id, product)
        await notify(turn, "Добавлено в корзину.")

    async def search(self, turn: Turn, query: str) -> None:
        page = await self._catalog.search(turn.home, turn.account_id, turn.kind, query, limit=PAGE)
        text, keyboard = catalog_page(
            f"Поиск: {query}",
            page.items,
            has_next=False,
            empty="По запросу ничего не нашлось. Уточните слова, бренд или цену.",
        )
        await reply(turn, text, keyboard)

    async def _show(self, turn: Turn, category: str | None, cursor: str | None) -> None:
        page = await self._catalog.page(
            turn.home,
            turn.account_id,
            CatalogQuery(turn.kind, category, "", cursor, PAGE),
        )
        await self._sessions.set(
            turn.home,
            turn.account_id,
            turn.update.user.id,
            "browse",
            {"category": category or "", "cursor": page.next_cursor or ""},
        )
        title = category_label(category) if category else "Все товары"
        text, keyboard = catalog_page(title, page.items, has_next=page.next_cursor is not None)
        await reply(turn, text, keyboard)
