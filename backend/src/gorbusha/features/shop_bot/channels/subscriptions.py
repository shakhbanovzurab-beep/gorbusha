"""The showcase's consumer of its own fact: a changed request becomes a message."""

from datetime import timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.subscriptions import EventSubscription, ReceivedEvent
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.core.tasks.sender import TaskSender
from gorbusha.features.shop_bot.channels.tasks import ITEMS_CHANGED_NOTICE, RequestNoticePayload
from gorbusha.features.shop_bot.contracts.events import ShopOrderItemsChanged


def subscriptions(tasks: TaskSender) -> tuple[EventSubscription[Any], ...]:
    """Telegram is called from a task: a delivery's transaction holds no external call."""

    async def items_changed(
        session: AsyncSession, received: ReceivedEvent[ShopOrderItemsChanged]
    ) -> None:
        event = received.event
        await tasks.send(
            ITEMS_CHANGED_NOTICE,
            RequestNoticePayload(
                org_id=event.org_id, account_id=event.org_id, order_id=event.order_id
            ),
        )

    return (
        EventSubscription(
            consumer="shop_bot.items_changed",
            event=ShopOrderItemsChanged,
            queue=TaskQueue.DEFAULT,
            deadline=timedelta(seconds=30),
            handle=items_changed,
        ),
    )
