"""Basket actions of the showcase."""

from decimal import Decimal
from uuid import UUID

from gorbusha.features.shop_bot.application.carts import Carts
from gorbusha.features.shop_bot.application.catalog import ShopCatalog
from gorbusha.features.shop_bot.application.context import Turn
from gorbusha.features.shop_bot.application.reply import notify, reply, send
from gorbusha.features.shop_bot.application.screens import ask_name, main_menu
from gorbusha.features.shop_bot.application.screens import cart as cart_screen
from gorbusha.features.shop_bot.application.sessions import ShopSessions
from gorbusha.features.shop_bot.domain.shop import cart_total, money


class CartFlow:
    """Showing and changing the basket, and starting a checkout."""

    def __init__(self, carts: Carts, catalog: ShopCatalog, sessions: ShopSessions) -> None:
        self._carts = carts
        self._catalog = catalog
        self._sessions = sessions

    async def cart(self, turn: Turn, data: str) -> None:
        del data
        await self.show(turn)

    async def change(self, turn: Turn, data: str) -> None:
        try:
            _, action, raw = data.split(":", 2)
            item_id = UUID(raw)
        except ValueError, TypeError:
            await self.show(turn)
            return
        delta = -10_000 if action == "del" else (1 if action == "+" else -1)
        await self._carts.change(turn.home, turn.account_id, turn.customer.id, item_id, delta)
        await self.show(turn)

    async def clear(self, turn: Turn, data: str) -> None:
        del data
        await self._carts.clear(turn.home, turn.account_id, turn.customer.id)
        await self.show(turn)

    async def start(self, turn: Turn, data: str) -> None:
        del data
        lines = await self._carts.lines(turn.home, turn.account_id, turn.customer.id)
        if not lines:
            await send(turn, "Корзина пуста.")
            return
        total = cart_total(lines)
        min_order = await self._catalog.min_order(turn.home, turn.account_id, turn.kind)
        if min_order > total:
            missing = Decimal(min_order) - total
            await notify(
                turn,
                f"Минимальная сумма заказа — {money(Decimal(min_order))} ₽. "
                f"Добавьте ещё на {money(missing)} ₽.",
            )
            await self.show(turn)
            return
        await self._sessions.set(turn.home, turn.account_id, turn.update.user.id, "name")
        text, keyboard = ask_name()
        await reply(turn, text, keyboard)

    async def cancel(self, turn: Turn, data: str) -> None:
        del data
        await self._sessions.clear(turn.home, turn.account_id, turn.update.user.id)
        await notify(turn, "Оформление отменено.")
        text, keyboard = main_menu(turn.settings, turn.account.name)
        await reply(turn, text, keyboard)

    async def show(self, turn: Turn) -> None:
        lines = await self._carts.lines(turn.home, turn.account_id, turn.customer.id)
        min_order = await self._catalog.min_order(turn.home, turn.account_id, turn.kind)
        text, keyboard = cart_screen(lines, cart_total(lines), min_order=min_order)
        await reply(turn, text, keyboard)
