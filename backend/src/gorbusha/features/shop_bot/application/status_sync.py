"""The platform's «Продажи -> API» status changes reach the buyer in Telegram."""

from datetime import timedelta
from typing import Any, Final

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.subscriptions import EventSubscription, ReceivedEvent
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.orders.contracts.events import OrderStatusChanged
from gorbusha.features.shop_bot.application.orders import ShopOrders
from gorbusha.features.shop_bot.application.screens import status_message
from gorbusha.features.shop_bot.contracts.bot import BOT_SENDER, BotTarget

DEADLINE: Final = timedelta(seconds=30)


def subscriptions(orders: ShopOrders, ports: PortDirectory) -> tuple[EventSubscription[Any], ...]:
    """One consumer: a platform status change updates the request and notifies its buyer."""

    async def order_status(
        session: AsyncSession, received: ReceivedEvent[OrderStatusChanged]
    ) -> None:
        event = received.event
        order = await orders.sync_platform_status(
            session, event.supplier_org_id, event.order_id, event.to_status
        )
        if order is None:
            return
        sender = ports.get(BOT_SENDER)
        await sender.send(
            BotTarget(received.scope.home, event.supplier_org_id, order.telegram_user_id),
            status_message(order),
        )

    return (
        EventSubscription(
            consumer="shop_bot.order_status",
            event=OrderStatusChanged,
            queue=TaskQueue.DEFAULT,
            deadline=DEADLINE,
            handle=order_status,
        ),
    )
