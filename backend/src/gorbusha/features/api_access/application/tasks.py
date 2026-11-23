"""Task declarations of webhook delivery and its dispatcher (G5.5)."""

from datetime import timedelta
from typing import Final
from uuid import UUID

from gorbusha.core.kernel.homes import Home
from gorbusha.core.tasks.declaration import NO_RETRY, TaskDeclaration, TaskKind
from gorbusha.core.tasks.payloads import HomeTaskPayload, TaskPayload
from gorbusha.core.tasks.queues import TaskQueue


class WebhookPayload(TaskPayload):
    """One delivery attempt in one account."""

    home: Home
    account_id: UUID
    delivery_id: UUID


DELIVER_WEBHOOK: Final = TaskDeclaration(
    name="api_access.deliver_webhook",
    queue=TaskQueue.DEFAULT,
    payload=WebhookPayload,
    deadline=timedelta(seconds=30),
    retry=NO_RETRY,
)

POLL_TELEGRAM: Final = TaskDeclaration(
    name="api_access.poll_telegram",
    queue=TaskQueue.DEFAULT,
    payload=HomeTaskPayload,
    deadline=timedelta(minutes=1),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)

DISPATCH_WEBHOOKS: Final = TaskDeclaration(
    name="api_access.dispatch_webhooks",
    queue=TaskQueue.DEFAULT,
    payload=HomeTaskPayload,
    deadline=timedelta(seconds=30),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
