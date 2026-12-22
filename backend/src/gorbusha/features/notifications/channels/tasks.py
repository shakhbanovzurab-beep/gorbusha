"""The notification queue's periodic sweep, send, fanout and purge tasks."""

from datetime import timedelta
from typing import Any, Final

import structlog

from gorbusha.core.schedule.jobs import DueRowSource, PeriodicJob
from gorbusha.core.tasks.declaration import (
    NO_RETRY,
    RETRY_TRANSIENT,
    TaskDeclaration,
    TaskHandler,
    TaskKind,
)
from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.core.tasks.sender import TaskSender
from gorbusha.features.notifications.application.call_push import CallPush
from gorbusha.features.notifications.application.delivery import PushDelivery
from gorbusha.features.notifications.application.fanout import Fanout
from gorbusha.features.notifications.application.payloads import (
    CallPushPayload,
    FanoutPayload,
    SendPushPayload,
)
from gorbusha.features.notifications.application.tasks import CALL_PUSH

log = structlog.stdlib.get_logger(__name__)
SWEEP_PUSH: Final = TaskDeclaration(
    name="notifications.sweep",
    queue=TaskQueue.CRITICAL,
    payload=ScopedTaskPayload,
    deadline=timedelta(seconds=30),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
SEND_PUSH: Final = TaskDeclaration(
    name="notifications.send",
    queue=TaskQueue.DEFAULT,
    payload=SendPushPayload,
    deadline=timedelta(seconds=30),
    retry=RETRY_TRANSIENT,
)
FANOUT_PUSH: Final = TaskDeclaration(
    name="notifications.fanout",
    queue=TaskQueue.DEFAULT,
    payload=FanoutPayload,
    deadline=timedelta(seconds=30),
    retry=RETRY_TRANSIENT,
)
PURGE_PUSH: Final = TaskDeclaration(
    name="notifications.purge",
    queue=TaskQueue.BULK,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=10),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
DUE_SOURCES: Final = (DueRowSource(SWEEP_PUSH, every=timedelta(seconds=2)),)
PERIODIC_JOBS: Final = (PeriodicJob(PURGE_PUSH, every=timedelta(days=1)),)


def task_handlers(
    delivery: PushDelivery, fanout: Fanout, calls: CallPush, sender: TaskSender
) -> tuple[TaskHandler[Any], ...]:
    """Bind the sweep, send, fanout, call and purge handlers to the process."""

    async def sweep(_payload: ScopedTaskPayload) -> None:
        await hand_over(delivery, sender)

    async def send(payload: SendPushPayload) -> None:
        await delivery.send(payload.delivery_id, payload.scope())

    async def fanout_notification(payload: FanoutPayload) -> None:
        # Обход раз в 2 секунды — страховка: только что поставленное уходит сразу.
        if await fanout.run(payload):
            await hand_over(delivery, sender)

    async def call(payload: CallPushPayload) -> None:
        if await calls.run(payload):
            await hand_over(delivery, sender)

    async def purge(_payload: ScopedTaskPayload) -> None:
        await delivery.purge()

    return (
        TaskHandler(SWEEP_PUSH, sweep),
        TaskHandler(SEND_PUSH, send),
        TaskHandler(FANOUT_PUSH, fanout_notification),
        TaskHandler(CALL_PUSH, call),
        TaskHandler(PURGE_PUSH, purge),
    )


async def hand_over(delivery: PushDelivery, sender: TaskSender) -> None:
    """Queue a send task for every due delivery; what does not fit waits for the next sweep."""
    for claimed in await delivery.claim():
        payload = SendPushPayload(user_id=claimed.user_id, delivery_id=claimed.delivery_id)
        try:
            await sender.send(SEND_PUSH, payload)
        except TaskQueueUnavailableError:
            log.warning("Отправка push не поставлена: очередь недоступна")
            return
