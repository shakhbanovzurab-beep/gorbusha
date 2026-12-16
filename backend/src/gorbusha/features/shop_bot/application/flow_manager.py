"""The manager's buttons on a request card."""

import re
from uuid import UUID

from gorbusha.features.shop_bot.application.context import Turn
from gorbusha.features.shop_bot.application.order_screens import manager_card
from gorbusha.features.shop_bot.application.orders import ShopOrders
from gorbusha.features.shop_bot.application.reply import notify, reply, send_to
from gorbusha.features.shop_bot.application.screens import status_message

MANAGER = re.compile(r"^m:([0-9a-f-]{36}):(confirmed|packed|shipped|done|cancelled)$")


class ManagerFlow:
    """Only the configured manager username may move a request from an existing card."""

    def __init__(self, orders: ShopOrders) -> None:
        self._orders = orders

    async def manager(self, turn: Turn, data: str) -> None:
        username = (turn.update.user.username or "").strip().lstrip("@").casefold()
        manager = (turn.settings.manager_username or "").strip().casefold()
        if not manager or username != manager:
            await notify(turn, "Недостаточно прав.")
            return
        parsed = MANAGER.fullmatch(data)
        if parsed is None:
            return
        order = await self._orders.change_status(
            turn.account_id, UUID(parsed.group(1)), parsed.group(2)
        )
        if turn.update.message_id is not None:
            text, keyboard = manager_card(order)
            await reply(turn, text, keyboard)
        await send_to(turn, order.telegram_user_id, status_message(order))
