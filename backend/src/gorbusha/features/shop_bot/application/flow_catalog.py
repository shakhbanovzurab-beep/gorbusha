"""Catalogue navigation of the showcase."""

import asyncio

from gorbusha.features.shop_bot.application.carts import Carts
from gorbusha.features.shop_bot.application.catalog import (
    CatalogQuery,
    ShopCatalog,
    ShopProduct,
    category_label,
)
from gorbusha.features.shop_bot.application.context import Turn
from gorbusha.features.shop_bot.application.favorites import Favorites
from gorbusha.features.shop_bot.application.reply import notify, reply
from gorbusha.features.shop_bot.application.screens import catalog_page, product_card
from gorbusha.features.shop_bot.application.screens import categories as categories_screen
from gorbusha.features.shop_bot.application.sessions import ShopSessions
from gorbusha.features.shop_bot.contracts.bot import BotSender, BotTarget
from gorbusha.features.workspaces.contracts import AccountKind

PAGE = 8
ADDED_SECONDS = 0.5
# Задачи возврата кнопки держим до конца, иначе сборщик может отменить их на полпути.
_TASKS: set[asyncio.Task[None]] = set()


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
        await self._sessions.clear(turn.account_id, turn.update.user.id)
        await self.categories(turn, "")

    async def categories(self, turn: Turn, data: str) -> None:
        del data
        if turn.kind is AccountKind.STORE:
            items = await self._catalog.categories(turn.account_id, turn.kind)
            if not items:
                await self._show(turn, None, None)
                return
            await self._sessions.set(
                turn.account_id,
                turn.update.user.id,
                "browse",
                {"family": "", "category": "", "sort": "", "cursor": ""},
            )
            text, keyboard = categories_screen(items, prefix="cat", title="Категории")
            await reply(turn, text, keyboard)
            return
        items = await self._catalog.families(turn.account_id, turn.kind)
        await self._sessions.set(
            turn.account_id,
            turn.update.user.id,
            "browse",
            {"family": "", "category": "", "sort": "", "cursor": ""},
        )
        text, keyboard = categories_screen(items)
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
        await self._show(
            turn,
            str(payload.get("category") or "") or None,
            str(payload.get("cursor") or "") or None,
        )

    async def _show_family(self, turn: Turn, family: str, *, sort: str = "") -> None:
        page = await self._catalog.family_page(
            turn.account_id, turn.kind, family, sort=sort, limit=50
        )
        await self._sessions.set(
            turn.account_id,
            turn.update.user.id,
            "browse",
            {"family": family, "category": "", "sort": sort, "cursor": ""},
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
        await self._show(turn, None, None)

    async def category(self, turn: Turn, data: str) -> None:
        try:
            index = int(data[4:])
        except ValueError:
            index = -1
        items = await self._catalog.categories(turn.account_id, turn.kind)
        chosen = items[index] if 0 <= index < len(items) else None
        await self._show(turn, chosen, None)

    async def next(self, turn: Turn, data: str) -> None:
        del data
        session = await self._sessions.get(turn.account_id, turn.update.user.id)
        payload = {} if session is None else session.payload
        await self._show(
            turn,
            str(payload.get("category") or "") or None,
            str(payload.get("cursor") or "") or None,
        )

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
        category = str(payload.get("category") or "")
        if family:
            families = await self._catalog.families(turn.account_id, turn.kind)
            if family in families:
                return f"fam:{families.index(family)}"
        if category:
            categories = await self._catalog.categories(turn.account_id, turn.kind)
            if category in categories:
                return f"cat:{categories.index(category)}"
        return "catalog"

    async def add(self, turn: Turn, data: str) -> None:
        raw = data[4:]
        ref, _, country = raw.partition(":")
        product = await self._catalog.product(turn.account_id, turn.kind, ref)
        if product is None:
            await notify(turn, "Товар не найден.")
            return
        if country:
            product = await self._catalog.country_product(turn.account_id, turn.kind, ref, country)
            if product is None:
                await notify(turn, "Предложение этой страны не найдено.")
                return
        change = await self._carts.add(turn.account_id, turn.customer.id, product)
        favorite = await self._favorites.has(turn.account_id, turn.customer.id, product.ref)
        notice = f"Доступно {max(0, product.stock)} шт." if change.limited else None
        text, keyboard = product_card(
            product, favorite=favorite, added=not change.limited, add_notice=notice
        )
        if turn.update.message_id is not None:
            target = BotTarget(turn.account_id, turn.update.chat_id)
            await turn.sender.edit(target, turn.update.message_id, text, keyboard)
            task = asyncio.create_task(
                self._restore_added(
                    turn.sender, target, turn.update.message_id, product, favorite=favorite
                )
            )
            _TASKS.add(task)
            task.add_done_callback(_TASKS.discard)
            return
        await reply(turn, text, keyboard)

    async def _restore_added(
        self,
        sender: BotSender,
        target: BotTarget,
        message_id: int,
        product: ShopProduct,
        *,
        favorite: bool,
    ) -> None:
        await asyncio.sleep(ADDED_SECONDS)
        text, keyboard = product_card(product, favorite=favorite)
        await sender.edit(target, message_id, text, keyboard)

    async def search(self, turn: Turn, query: str) -> None:
        page = await self._catalog.search(turn.account_id, turn.kind, query, limit=PAGE)
        await self._sessions.set(
            turn.account_id,
            turn.update.user.id,
            "browse",
            {"family": "", "category": "", "cursor": ""},
        )
        text, keyboard = catalog_page(
            f"Поиск: {query}",
            page.items,
            has_next=False,
            show_categories=await self._categories_visible(turn),
            empty="По запросу ничего не нашлось. Уточните слова, бренд или цену.",
        )
        await reply(turn, text, keyboard)

    async def _show(self, turn: Turn, category: str | None, cursor: str | None) -> None:
        page = await self._catalog.page(
            turn.account_id,
            CatalogQuery(turn.kind, category, "", cursor, PAGE),
        )
        await self._sessions.set(
            turn.account_id,
            turn.update.user.id,
            "browse",
            {"category": category or "", "cursor": page.next_cursor or ""},
        )
        if category is None:
            title = "Все товары"
        elif turn.kind is AccountKind.STORE:
            title = category
        else:
            title = category_label(category)
        text, keyboard = catalog_page(
            title,
            page.items,
            has_next=page.next_cursor is not None,
            show_categories=await self._categories_visible(turn),
        )
        await reply(turn, text, keyboard)

    async def _categories_visible(self, turn: Turn) -> bool:
        if turn.kind is not AccountKind.STORE:
            return True
        return bool(await self._catalog.categories(turn.account_id, turn.kind))
