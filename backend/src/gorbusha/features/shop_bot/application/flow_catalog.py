"""Catalogue navigation of the showcase."""

from gorbusha.features.inventory.contracts.assortment import StorefrontCategory
from gorbusha.features.shop_bot.application.carts import Carts
from gorbusha.features.shop_bot.application.catalog import CatalogQuery, ShopCatalog
from gorbusha.features.shop_bot.application.catalog_add import add_product
from gorbusha.features.shop_bot.application.catalog_sorting import bounded_cursors, page_cursors
from gorbusha.features.shop_bot.application.context import Turn
from gorbusha.features.shop_bot.application.favorites import Favorites
from gorbusha.features.shop_bot.application.reply import notify, reply
from gorbusha.features.shop_bot.application.screens import catalog_page, product_card
from gorbusha.features.shop_bot.application.screens import categories as categories_screen
from gorbusha.features.shop_bot.application.search_mode import with_exit
from gorbusha.features.shop_bot.application.search_plan import extreme_label, parse_search_plan
from gorbusha.features.shop_bot.application.sessions import ShopSessions
from gorbusha.features.shop_bot.application.store_categories import (
    category_has_children,
    find_category,
    store_categories_screen,
    store_category_screen,
)
from gorbusha.features.workspaces.contracts import AccountKind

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

    async def _remember(self, turn: Turn, payload: dict[str, object]) -> None:
        await self._sessions.set(turn.account_id, turn.update.user.id, "browse", payload)

    async def catalog(self, turn: Turn, data: str) -> None:
        del data
        await self._sessions.clear(turn.account_id, turn.update.user.id)
        await self.categories(turn, "")

    async def categories(self, turn: Turn, data: str) -> None:
        del data
        if turn.kind is AccountKind.STORE:
            store_categories = await self._catalog.store_categories(turn.account_id)
            if not store_categories:
                await self._show_all(turn)
                return
            await self._remember(turn, {"family": "", "category_id": "", "sort": "", "cursor": ""})
            text, keyboard = store_categories_screen(store_categories)
            await reply(turn, text, keyboard)
            return
        families = await self._catalog.families(turn.account_id, turn.kind)
        await self._remember(turn, {"family": "", "category_id": "", "sort": "", "cursor": ""})
        text, keyboard = categories_screen(families)
        await reply(turn, text, keyboard)

    async def family(self, turn: Turn, data: str) -> None:
        try:
            index = int(data[4:])
        except ValueError:
            index = -1
        items = await self._catalog.families(turn.account_id, turn.kind)
        chosen = items[index] if 0 <= index < len(items) else None
        if chosen is None:
            await self.categories(turn, "")
            return
        session = await self._sessions.get(turn.account_id, turn.update.user.id)
        payload = {} if session is None else dict(session.payload)
        sort = str(payload.get("sort") or "") if payload.get("family") == chosen else ""
        await self._show_family(turn, chosen, sort=sort)

    async def sort(self, turn: Turn, data: str) -> None:
        action = data.split(":", 1)[1] if ":" in data else ""
        if action not in {"asc", "desc"}:
            return
        session = await self._sessions.get(turn.account_id, turn.update.user.id)
        payload = {} if session is None else dict(session.payload)
        family = str(payload.get("family") or "")
        if family:
            await self._show_family(turn, family, sort=action)
            return
        category_id = str(payload.get("category_id") or "")
        if category_id and turn.kind is AccountKind.STORE:
            chosen = find_category(
                await self._catalog.store_categories(turn.account_id), category_id
            )
            if chosen is not None:
                await self._show_category(turn, chosen, None, action)
                return
        await self._show_all(turn, action)

    async def _show_family(self, turn: Turn, family: str, *, sort: str = "") -> None:
        page = await self._catalog.family_page(
            turn.account_id, turn.kind, family, sort=sort, limit=50
        )
        await self._remember(
            turn, {"family": family, "category_id": "", "sort": sort, "cursor": ""}
        )
        text, keyboard = catalog_page(
            family,
            page.items,
            has_next=False,
            show_sort=True,
            empty="В этой категории пока нет товаров.",
        )
        await reply(turn, text, keyboard)

    async def all(self, turn: Turn, data: str) -> None:
        del data
        await self._show_all(turn)

    async def category(self, turn: Turn, data: str) -> None:
        chosen = find_category(await self._catalog.store_categories(turn.account_id), data[4:])
        if chosen is None:
            await self.categories(turn, "")
            return
        await self._show_category(turn, chosen, None)

    async def next(self, turn: Turn, data: str) -> None:
        del data
        session = await self._sessions.get(turn.account_id, turn.update.user.id)
        payload = {} if session is None else session.payload
        cursors = page_cursors(payload)
        if cursors:
            next_cursor = str(payload.get("next") or "")
            if next_cursor:
                await self._show_all_at(
                    turn, [*cursors, next_cursor], str(payload.get("sort") or "")
                )
            return
        category_id = str(payload.get("category_id") or "")
        if category_id and turn.kind is AccountKind.STORE:
            chosen = find_category(
                await self._catalog.store_categories(turn.account_id), category_id
            )
            if chosen is not None:
                await self._show_category(
                    turn,
                    chosen,
                    str(payload.get("cursor") or "") or None,
                    str(payload.get("sort") or ""),
                )
                return
        await self._show_all(turn)

    async def previous(self, turn: Turn, data: str) -> None:
        del data
        session = await self._sessions.get(turn.account_id, turn.update.user.id)
        payload = {} if session is None else session.payload
        cursors = page_cursors(payload)
        if len(cursors) > 1:
            await self._show_all_at(turn, cursors[:-1], str(payload.get("sort") or ""))
            return
        await self.categories(turn, "")

    async def product(self, turn: Turn, data: str) -> None:
        product = await self._catalog.product(turn.account_id, turn.kind, data[2:])
        if product is None:
            await notify(turn, "Товар не найден.")
            return
        favorite = await self._favorites.has(turn.account_id, turn.customer.id, product.ref)
        text, keyboard = product_card(product, favorite=favorite, back=await self._back(turn))
        await reply(turn, text, keyboard)

    async def country(self, turn: Turn, data: str) -> None:
        try:
            _, ref, code = data.split(":", 2)
            code = code.strip().upper()
        except ValueError:
            return
        product = await self._catalog.country_product(turn.account_id, turn.kind, ref, code)
        if product is None:
            await notify(turn, "Предложение этой страны не найдено.")
            return
        favorite = await self._favorites.has(turn.account_id, turn.customer.id, product.ref)
        text, keyboard = product_card(
            product,
            favorite=favorite,
            selected_country=code,
            back=await self._back(turn),
        )
        await reply(turn, text, keyboard)

    async def _back(self, turn: Turn) -> str:
        session = await self._sessions.get(turn.account_id, turn.update.user.id)
        payload = {} if session is None else session.payload
        family = str(payload.get("family") or "")
        if family:
            families = await self._catalog.families(turn.account_id, turn.kind)
            if family in families:
                return f"fam:{families.index(family)}"
            return "catalog"
        category_id = str(payload.get("category_id") or "")
        if category_id:
            categories = await self._catalog.store_categories(turn.account_id)
            if find_category(categories, category_id) is not None:
                return f"cat:{category_id}"
        return "catalog"

    async def add(self, turn: Turn, data: str) -> None:
        await add_product(turn, self._catalog, self._carts, self._favorites, data)

    async def search(self, turn: Turn, query: str, *, persistent: bool = True) -> None:
        plan = parse_search_plan(query)
        page = await self._catalog.search(turn.account_id, turn.kind, query, limit=PAGE)
        payload: dict[str, object] = {"family": "", "category_id": "", "cursor": ""}
        if persistent:
            payload["search"] = True
        await self._remember(turn, payload)
        if plan.extreme and page.items:
            product = page.items[0]
            favorite = await self._favorites.has(turn.account_id, turn.customer.id, product.ref)
            card, keyboard = product_card(product, favorite=favorite, back=await self._back(turn))
            await reply(
                turn,
                f"<b>{extreme_label(plan)} по запросу</b>\n\n{card}",
                with_exit(keyboard) if persistent else keyboard,
            )
            return
        text, keyboard = catalog_page(
            f"Поиск: {query}",
            page.items,
            has_next=False,
            show_categories=await self._categories_visible(turn),
            empty="По запросу ничего не нашлось. Уточните слова, бренд или цену.",
        )
        await reply(turn, text, with_exit(keyboard) if persistent else keyboard)

    async def _show_all(self, turn: Turn, sort: str = "") -> None:
        await self._show_all_at(turn, [""], sort)

    async def _show_all_at(self, turn: Turn, cursors: list[str], sort: str) -> None:
        page = await self._catalog.page(
            turn.account_id,
            CatalogQuery(turn.kind, None, "", cursors[-1] or None, PAGE, sort),
        )
        kept = bounded_cursors(cursors)
        await self._remember(
            turn,
            {
                "family": "",
                "category_id": "",
                "sort": sort,
                "cursor": page.next_cursor or "",
                "cursors": kept,
                "next": page.next_cursor or "",
            },
        )
        text, keyboard = catalog_page(
            "Все товары",
            page.items,
            has_next=page.next_cursor is not None,
            show_sort=True,
            all_products=True,
        )
        await reply(turn, text, keyboard)

    async def _show_category(
        self, turn: Turn, category: StorefrontCategory, cursor: str | None, sort: str = ""
    ) -> None:
        categories = await self._catalog.store_categories(turn.account_id)
        has_children = category_has_children(categories, category.id)
        page = (
            None
            if has_children
            else await self._catalog.page(
                turn.account_id,
                CatalogQuery(turn.kind, category.name, "", cursor, PAGE, sort),
            )
        )
        await self._remember(
            turn,
            {
                "family": "",
                "category_id": str(category.id),
                "sort": "" if has_children else sort,
                "cursor": "" if page is None else page.next_cursor or "",
            },
        )
        text, keyboard = store_category_screen(
            category,
            categories,
            () if page is None else page.items,
            has_next=page is not None and page.next_cursor is not None,
        )
        await reply(turn, text, keyboard)

    async def _categories_visible(self, turn: Turn) -> bool:
        if turn.kind is not AccountKind.STORE:
            return True
        return bool(await self._catalog.store_categories(turn.account_id))
