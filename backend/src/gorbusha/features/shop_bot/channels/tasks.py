"""Background work of the showcase: messages to buyers about their requests."""

from datetime import timedelta
from typing import Any, Final
from uuid import UUID

from gorbusha.core.tasks.declaration import RETRY_TRANSIENT, TaskDeclaration, TaskHandler
from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.shop_bot.application.buyer_notices import BuyerNotices


class RequestNoticePayload(ScopedTaskPayload):
    """The request of an account whose buyer is to be told."""

    account_id: UUID
    order_id: UUID


ITEMS_CHANGED_NOTICE: Final = TaskDeclaration(
    name="shop_bot.items_changed_notice",
    queue=TaskQueue.DEFAULT,
    payload=RequestNoticePayload,
    deadline=timedelta(seconds=30),
    retry=RETRY_TRANSIENT,
)


def task_handlers(notices: BuyerNotices) -> tuple[TaskHandler[Any], ...]:
    """The showcase's tasks bound to this process."""

    async def items_changed(payload: RequestNoticePayload) -> None:
        await notices.items_changed(payload.account_id, payload.order_id)

    return (TaskHandler(ITEMS_CHANGED_NOTICE, items_changed),)
