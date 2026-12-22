"""The call alert's task: application code queues it, the worker runs it (ADR 0112)."""

from datetime import timedelta
from typing import Final

from gorbusha.core.tasks.declaration import RETRY_TRANSIENT, TaskDeclaration
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.notifications.application.payloads import CallPushPayload

# Очередь critical: звонок звонит минуту и не ждёт за рассылками.
CALL_PUSH: Final = TaskDeclaration(
    name="notifications.call",
    queue=TaskQueue.CRITICAL,
    payload=CallPushPayload,
    deadline=timedelta(seconds=30),
    retry=RETRY_TRANSIENT,
)
