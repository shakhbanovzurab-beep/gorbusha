"""Webhook delivery tasks of the api_access slice (G5.5)."""

from datetime import timedelta
from typing import Any, Final

from gorbusha.core.schedule.jobs import DueRowSource
from gorbusha.core.tasks.declaration import TaskHandler
from gorbusha.core.tasks.payloads import HomeTaskPayload
from gorbusha.features.api_access.application.deliveries import WebhookDeliveries
from gorbusha.features.api_access.application.tasks import (
    DELIVER_WEBHOOK,
    DISPATCH_WEBHOOKS,
    POLL_TELEGRAM,
    WebhookPayload,
)
from gorbusha.features.api_access.application.telegram import Telegram

DUE_SOURCES: Final = (
    DueRowSource(DISPATCH_WEBHOOKS, every=timedelta(seconds=5)),
    DueRowSource(POLL_TELEGRAM, every=timedelta(seconds=30)),
)


def task_handlers(
    deliveries: WebhookDeliveries, telegram: Telegram
) -> tuple[TaskHandler[Any], ...]:
    """The dispatcher and one signed delivery attempt."""

    async def dispatch(payload: HomeTaskPayload) -> None:
        await deliveries.dispatch(payload.home)

    async def deliver(payload: WebhookPayload) -> None:
        await deliveries.deliver(payload.home, payload.account_id, payload.delivery_id)

    async def poll(payload: HomeTaskPayload) -> None:
        await telegram.poll(payload.home)

    return (
        TaskHandler(DISPATCH_WEBHOOKS, dispatch),
        TaskHandler(DELIVER_WEBHOOK, deliver),
        TaskHandler(POLL_TELEGRAM, poll),
    )
