"""Telling a buyer in Telegram what the store changed in their request."""

from http import HTTPStatus
from uuid import UUID

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.shop_bot.application.order_screens import items_changed
from gorbusha.features.shop_bot.application.orders import ShopOrders
from gorbusha.features.shop_bot.contracts.bot import BOT_SENDER, BotTarget
from gorbusha.features.shop_bot.domain.shop import may_cancel


class BuyerNotices:
    """Sends the request as it stands now, so a late notice never shows an old composition."""

    def __init__(self, orders: ShopOrders, ports: PortDirectory) -> None:
        self._orders = orders
        self._ports = ports

    async def items_changed(self, account_id: UUID, order_id: UUID) -> None:
        """Tell the buyer; a request deleted or finished meanwhile needs no notice."""
        try:
            order = await self._orders.get(account_id, order_id)
        except AppError as error:
            if error.status != HTTPStatus.NOT_FOUND:
                raise
            return
        if may_cancel(order.status):
            await self._ports.get(BOT_SENDER).send(
                BotTarget(account_id, order.telegram_user_id), items_changed(order)
            )
