"""Basket actions of the showcase."""

import asyncio
from uuid import UUID

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.shop_bot.application.carts import Carts
from gorbusha.features.shop_bot.application.catalog import ShopCatalog
from gorbusha.features.shop_bot.application.context import Turn
from gorbusha.features.shop_bot.application.live_prices import live_lines
from gorbusha.features.shop_bot.application.menu_screens import main_menu
from gorbusha.features.shop_bot.application.order_screens import cart as cart_screen
from gorbusha.features.shop_bot.application.reply import notify, reply
from gorbusha.features.shop_bot.application.sessions import ShopSessions
from gorbusha.features.shop_bot.contracts.bot import BotSender, BotTarget
from gorbusha.features.shop_bot.domain.shop import CartLine, cart_total
from gorbusha.features.workspaces.contracts import AccountKind

NOTICE_SECONDS = 0.5
# Задачи возврата кнопки держим до конца, иначе сборщик может отменить их на полпути.
_TASKS: set[asyncio.Task[None]] = set()


class CartFlow:
    """Showing and changing the basket and starting the checkout cancellation."""

    def __init__(self, carts: Carts, catalog: ShopCatalog, sessions: ShopSessions) -> None:
        self._carts = carts
        self._catalog = catalog
        self._sessions = sessions

    async def cart(self, turn: Turn, data: str) -> None:
        del data
        await self.show(turn)

    async def page(self, turn: Turn, data: str) -> None:
        raw = data.split(":", 1)[1] if ":" in data else ""
        try:
            page = max(0, int(raw))
        except ValueError:
            page = 0
        await self.show(turn, page=page)

    async def change(self, turn: Turn, data: str) -> None:
        parts = data.split(":")
        try:
            action, raw = parts[1], parts[2]
            item_id = UUID(raw)
        except ValueError, IndexError:
            await self.show(turn)
            return
        page = _page_of(parts)
        delta = -10_000 if action == "del" else (1 if action == "+" else -1)
        notice: tuple[str, str] | None = None
        max_quantity: int | None = None
        if delta > 0:
            lines = await self._carts.lines(turn.account_id, turn.customer.id)
            item = next((line for line in lines if line.id == str(item_id)), None)
            product = (
                None
                if item is None
                else await self._catalog.product(turn.account_id, turn.kind, item.ref)
            )
            if product is None:
                await notify(turn, "Товар больше не доступен.")
                await self.show(turn, page=page)
                return
            max_quantity = max(0, product.stock)
            if item is not None and item.quantity + delta > max_quantity:
                notice = (str(item_id), f"Доступно {max_quantity} шт.")
        try:
            await self._carts.change(
                turn.account_id,
                turn.customer.id,
                item_id,
                delta,
                max_quantity=max_quantity,
            )
        except AppError:
            await self.show(turn, page=page)
            return
        await self.show(turn, notice=notice, page=page)
        if notice is not None and turn.update.message_id is not None:
            target = BotTarget(turn.account_id, turn.update.chat_id)
            task = asyncio.create_task(
                self._restore(
                    turn.sender,
                    target,
                    turn.update.message_id,
                    (turn.account_id, turn.customer.id, turn.kind, page),
                )
            )
            _TASKS.add(task)
            task.add_done_callback(_TASKS.discard)

    async def _restore(
        self,
        sender: BotSender,
        target: BotTarget,
        message_id: int,
        ids: tuple[UUID, UUID, AccountKind, int],
    ) -> None:
        account_id, customer_id, kind, page = ids
        await asyncio.sleep(NOTICE_SECONDS)
        lines = await self._lines(account_id, customer_id, kind)
        min_order = await self._catalog.min_order(account_id, kind)
        text, keyboard = cart_screen(lines, cart_total(lines), min_order=min_order, page=page)
        await sender.edit(target, message_id, text, keyboard)

    async def clear(self, turn: Turn, data: str) -> None:
        del data
        await self._carts.clear(turn.account_id, turn.customer.id)
        await self.show(turn)

    async def cancel(self, turn: Turn, data: str) -> None:
        del data
        await self._sessions.clear(turn.account_id, turn.update.user.id)
        await notify(turn, "Оформление отменено.")
        text, keyboard = main_menu(turn.settings)
        await reply(turn, text, keyboard)

    async def show(self, turn: Turn, notice: tuple[str, str] | None = None, page: int = 0) -> None:
        lines = await self._lines(turn.account_id, turn.customer.id, turn.kind)
        min_order = await self._catalog.min_order(turn.account_id, turn.kind)
        text, keyboard = cart_screen(
            lines, cart_total(lines), min_order=min_order, notice=notice, page=page
        )
        await reply(turn, text, keyboard)

    async def _lines(
        self, account_id: UUID, customer_id: UUID, kind: AccountKind
    ) -> tuple[CartLine, ...]:
        lines = await self._carts.lines(account_id, customer_id)
        return await live_lines(self._catalog, account_id, kind, lines)


def _page_of(parts: list[str]) -> int:
    if len(parts) < 4:
        return 0
    try:
        return max(0, int(parts[3]))
    except ValueError:
        return 0
