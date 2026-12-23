"""Checkout steps, saved profile data and submitting a request."""

from decimal import Decimal

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.shop_bot.application.carts import Carts
from gorbusha.features.shop_bot.application.catalog import ShopCatalog
from gorbusha.features.shop_bot.application.context import Turn
from gorbusha.features.shop_bot.application.customers import CustomerFacts, ShopCustomers
from gorbusha.features.shop_bot.application.expiring import schedule_delete
from gorbusha.features.shop_bot.application.live_prices import live_lines
from gorbusha.features.shop_bot.application.order_screens import cart as cart_screen
from gorbusha.features.shop_bot.application.order_screens import confirm
from gorbusha.features.shop_bot.application.orders import Checkout, ShopOrders
from gorbusha.features.shop_bot.application.reply import notify, reply, send
from gorbusha.features.shop_bot.application.screens import (
    ORDER_ACCEPTED_KEYBOARD,
    ask_address,
    ask_name,
    ask_phone,
    ask_username,
    order_accepted,
)
from gorbusha.features.shop_bot.application.sessions import SessionFacts, ShopSessions
from gorbusha.features.shop_bot.contracts.bot import BotTarget
from gorbusha.features.shop_bot.domain.products import ShopProduct
from gorbusha.features.shop_bot.domain.shop import (
    CartLine,
    cart_total,
    clean_name,
    clean_phone,
    clean_text,
    clean_username,
    money,
)

ACCEPTED_DELETE_SECONDS = 600.0


class CheckoutFlow:
    """Uses the saved buyer profile, checks live stock and submits the request."""

    def __init__(
        self,
        carts: Carts,
        catalog: ShopCatalog,
        customers: ShopCustomers,
        orders: ShopOrders,
        sessions: ShopSessions,
    ) -> None:
        self._carts = carts
        self._catalog = catalog
        self._customers = customers
        self._orders = orders
        self._sessions = sessions

    async def start(self, turn: Turn, data: str) -> None:
        del data
        lines = await self._carts.lines(turn.account_id, turn.customer.id)
        if not lines:
            await send(turn, "Корзина пуста.")
            return
        min_order = await self._catalog.min_order(turn.account_id, turn.kind)
        total = cart_total(lines)
        if min_order > total:
            await notify(
                turn,
                f"Минимальная сумма заказа — {money(Decimal(min_order))} ₽. "
                f"Добавьте ещё на {money(Decimal(min_order) - total)} ₽.",
            )
            await self._show_cart(turn)
            return
        _lines, _products, problem = await self._live(turn, lines)
        if problem is not None:
            await notify(turn, problem)
            await self._show_cart(turn)
            return
        customer = await self._fresh(turn)
        if await self._ask_missing_profile(turn, customer, preferred="name"):
            return
        await self._begin_confirm(turn)

    async def step(self, turn: Turn, session: SessionFacts) -> None:
        if session.state == "name":
            await self._step_name(turn)
        elif session.state == "username":
            await self._step_username(turn)
        elif session.state == "phone":
            await self._step_phone(turn)
        elif session.state == "address":
            await self._step_address(turn)
        else:
            await send(turn, "Нажмите «Подтвердить» или «Отмена».")

    async def _step_name(self, turn: Turn) -> None:
        name = clean_name(turn.update.text or "")
        if not name:
            await send(turn, "Напишите имя.")
            return
        await self._customers.update_profile(turn.account_id, turn.customer.id, {"name": name})
        if not await self._ask_missing_profile(turn, await self._fresh(turn), "username"):
            await self._begin_confirm(turn)

    async def _step_username(self, turn: Turn) -> None:
        try:
            username = clean_username(turn.update.text or "")
        except ValueError:
            await send(turn, "Проверьте Telegram username.")
            return
        await self._customers.update_profile(
            turn.account_id, turn.customer.id, {"username": username}
        )
        if not await self._ask_missing_profile(turn, await self._fresh(turn), "phone"):
            await self._begin_confirm(turn)

    async def _step_phone(self, turn: Turn) -> None:
        try:
            phone = clean_phone(turn.update.phone or turn.update.text or "")
        except ValueError:
            await send(turn, "Проверьте номер телефона.")
            return
        await self._customers.update_profile(turn.account_id, turn.customer.id, {"phone": phone})
        if not await self._ask_missing_profile(turn, await self._fresh(turn), "address"):
            await self._begin_confirm(turn)

    async def _step_address(self, turn: Turn) -> None:
        address = clean_text(turn.update.text or "", 500)
        if not address:
            await send(turn, "Укажите адрес доставки или напишите «самовывоз».")
            return
        await self._customers.update_profile(
            turn.account_id, turn.customer.id, {"address": address}
        )
        await self._begin_confirm(turn)

    async def place(self, turn: Turn, data: str) -> None:
        del data
        session = await self._sessions.get(turn.account_id, turn.update.user.id)
        if session is None or session.state != "confirm":
            await send(turn, "Начните оформление заново.")
            return
        customer = await self._fresh(turn)
        if not _checkout_complete(customer):
            await self._sessions.clear(turn.account_id, turn.update.user.id)
            await send(turn, "Заполните данные в разделе «Мои данные» и оформите заказ заново.")
            return
        lines = await self._carts.lines(turn.account_id, turn.customer.id)
        live_lines, products, problem = await self._live(turn, lines)
        if problem is not None:
            await self._sessions.clear(turn.account_id, turn.update.user.id)
            await notify(turn, problem)
            await self._show_cart(turn)
            return
        total = cart_total(live_lines)
        min_order = await self._catalog.min_order(turn.account_id, turn.kind)
        if total < min_order:
            await self._sessions.clear(turn.account_id, turn.update.user.id)
            await notify(
                turn,
                f"Минимальная сумма заказа — {money(Decimal(min_order))} ₽. "
                "Добавьте товаров и оформите заново.",
            )
            await self._show_cart(turn)
            return
        try:
            await self._orders.place(
                turn.account_id,
                customer,
                Checkout(
                    name=customer.name,
                    phone=customer.phone or "",
                    address=customer.address,
                    username=customer.username or "",
                ),
                bot_username=turn.update.bot_username or "telegram_bot",
                products=products,
            )
        except AppError:
            await self._sessions.clear(turn.account_id, turn.update.user.id)
            await send(turn, "Не удалось оформить заказ: товар закончился или изменился остаток.")
            await self._show_cart(turn)
            return
        await self._sessions.clear(turn.account_id, turn.update.user.id)
        accepted_id = await reply(turn, order_accepted(), ORDER_ACCEPTED_KEYBOARD)
        if accepted_id is not None:
            schedule_delete(
                turn.sender,
                BotTarget(turn.account_id, turn.update.chat_id),
                accepted_id,
                ACCEPTED_DELETE_SECONDS,
            )

    async def _ask_missing_profile(
        self, turn: Turn, customer: CustomerFacts, preferred: str
    ) -> bool:
        order = ("name", "username", "phone", "address")
        values = {
            "name": customer.name,
            "username": customer.username or "",
            "phone": customer.phone or "",
            "address": customer.address,
        }
        if preferred in order and not values[preferred].strip():
            next_state = preferred
        else:
            next_state = next((field for field in order if not values[field].strip()), "")
        if not next_state:
            return False
        await self._sessions.set(turn.account_id, turn.update.user.id, next_state)
        asks = {
            "name": ask_name,
            "username": ask_username,
            "phone": ask_phone,
            "address": ask_address,
        }
        text, keyboard = asks[next_state]()
        await reply(turn, text, keyboard)
        return True

    async def _begin_confirm(self, turn: Turn) -> None:
        lines = await self._carts.lines(turn.account_id, turn.customer.id)
        if not lines:
            await self._sessions.clear(turn.account_id, turn.update.user.id)
            await send(turn, "Корзина пуста.")
            return
        live_lines, _products, problem = await self._live(turn, lines)
        if problem is not None:
            await notify(turn, problem)
            await self._show_cart(turn)
            return
        customer = await self._fresh(turn)
        if not _checkout_complete(customer):
            await self._ask_missing_profile(turn, customer, "name")
            return
        await self._sessions.set(turn.account_id, turn.update.user.id, "confirm")
        text, keyboard = confirm(
            customer.name,
            customer.phone or "",
            customer.address,
            live_lines,
            cart_total(live_lines),
            username=customer.username or "",
        )
        await reply(turn, text, keyboard)

    async def _live(
        self, turn: Turn, lines: tuple[CartLine, ...]
    ) -> tuple[tuple[CartLine, ...], dict[str, ShopProduct], str | None]:
        updated: list[CartLine] = []
        products = await self._catalog.live(
            turn.account_id, turn.kind, [line.ref for line in lines]
        )
        for line in lines:
            product = products.get(line.ref)
            if product is None:
                return (), {}, f"Товар «{line.name}» больше не доступен."
            if product.stock <= 0:
                return (), {}, f"Товар «{product.name}» закончился."
            if line.quantity > product.stock:
                return (
                    (),
                    {},
                    f"Товар «{product.name}»: доступно {product.stock} шт. "
                    "Уменьшите количество в корзине.",
                )
            updated.append(
                CartLine(
                    line.id,
                    line.ref,
                    product.sku,
                    product.name,
                    product.price,
                    line.quantity,
                )
            )
        return tuple(updated), products, None

    async def _show_cart(self, turn: Turn) -> None:
        saved = await self._carts.lines(turn.account_id, turn.customer.id)
        lines = await live_lines(self._catalog, turn.account_id, turn.kind, saved)
        min_order = await self._catalog.min_order(turn.account_id, turn.kind)
        text, keyboard = cart_screen(lines, cart_total(lines), min_order=min_order)
        await reply(turn, text, keyboard)

    async def _fresh(self, turn: Turn) -> CustomerFacts:
        return await self._customers.get(turn.account_id, turn.customer.id) or turn.customer


def _checkout_complete(customer: CustomerFacts) -> bool:
    return customer.complete
