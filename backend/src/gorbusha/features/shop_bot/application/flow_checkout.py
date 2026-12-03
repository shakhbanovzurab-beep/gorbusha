"""Checkout steps and submitting a request."""

from decimal import Decimal

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.shop_bot.application.carts import Carts
from gorbusha.features.shop_bot.application.catalog import ShopCatalog
from gorbusha.features.shop_bot.application.context import Turn
from gorbusha.features.shop_bot.application.customers import ShopCustomers
from gorbusha.features.shop_bot.application.orders import Checkout, ShopOrders
from gorbusha.features.shop_bot.application.reply import notify, reply, send, send_to
from gorbusha.features.shop_bot.application.screens import (
    ask_address,
    ask_phone,
    confirm,
    manager_card,
    order_accepted,
)
from gorbusha.features.shop_bot.application.sessions import SessionFacts, ShopSessions
from gorbusha.features.shop_bot.domain.shop import (
    cart_total,
    clean_name,
    clean_phone,
    clean_text,
    money,
)


class CheckoutFlow:
    """Name, phone and address, then the manager's copy of the request."""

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

    async def step(self, turn: Turn, session: SessionFacts) -> None:
        payload = dict(session.payload)
        if session.state == "name":
            name = clean_name(turn.update.text or "")
            if not name:
                await send(turn, "Напишите имя.")
                return
            payload["name"] = name
            await self._sessions.set(
                turn.home, turn.account_id, turn.update.user.id, "phone", payload
            )
            text, keyboard = ask_phone()
        elif session.state == "phone":
            try:
                phone = clean_phone(turn.update.phone or turn.update.text or "")
            except ValueError:
                await send(turn, "Проверьте номер телефона.")
                return
            payload["phone"] = phone
            await self._customers.set_phone(turn.home, turn.account_id, turn.customer.id, phone)
            await self._sessions.set(
                turn.home, turn.account_id, turn.update.user.id, "address", payload
            )
            text, keyboard = ask_address()
        elif session.state == "address":
            payload["address"] = clean_text(turn.update.text or "", 500)
            await self._sessions.set(
                turn.home, turn.account_id, turn.update.user.id, "confirm", payload
            )
            lines = await self._carts.lines(turn.home, turn.account_id, turn.customer.id)
            text, keyboard = confirm(
                str(payload.get("name", "")),
                str(payload.get("phone", "")),
                str(payload.get("address", "")),
                lines,
                cart_total(lines),
            )
        else:
            await send(turn, "Нажмите «Подтвердить» или «Отмена».")
            return
        await reply(turn, text, keyboard)

    async def place(self, turn: Turn, data: str) -> None:
        del data
        session = await self._sessions.get(turn.home, turn.account_id, turn.update.user.id)
        if session is None or session.state != "confirm":
            await send(turn, "Начните оформление заново.")
            return
        payload = session.payload
        lines = await self._carts.lines(turn.home, turn.account_id, turn.customer.id)
        min_order = await self._catalog.min_order(turn.home, turn.account_id, turn.kind)
        if cart_total(lines) < min_order:
            await self._sessions.clear(turn.home, turn.account_id, turn.update.user.id)
            await notify(
                turn,
                f"Минимальная сумма заказа — {money(Decimal(min_order))} ₽. "
                "Добавьте товаров и оформите заново.",
            )
            return
        try:
            order = await self._orders.place(
                turn.home,
                turn.account_id,
                turn.customer,
                Checkout(
                    name=str(payload.get("name", "")),
                    phone=str(payload.get("phone", "")),
                    address=str(payload.get("address", "")),
                ),
                shop_name=turn.settings.title or turn.account.name,
            )
        except AppError as error:
            await send(turn, f"Не удалось: {error.code}")
            return
        await self._sessions.clear(turn.home, turn.account_id, turn.update.user.id)
        await send(turn, order_accepted(order))
        manager_chat_id = turn.settings.manager_chat_id
        if manager_chat_id is not None and int(manager_chat_id) != turn.update.chat_id:
            # Менеджер в отдельном чате получает карточку; покупатель — только подтверждение.
            text, keyboard = manager_card(order)
            await send_to(turn, int(manager_chat_id), text, keyboard)
