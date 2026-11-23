"""Orders' scheduled work (G2.6)."""

from datetime import timedelta
from typing import Any, Final

from gorbusha.core.schedule.jobs import PeriodicJob
from gorbusha.core.tasks.declaration import NO_RETRY, TaskDeclaration, TaskHandler, TaskKind
from gorbusha.core.tasks.payloads import HomeTaskPayload
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.orders.application.expiry import ExpireReservations

EXPIRE_RESERVATIONS: Final = TaskDeclaration(
    name="orders.reservations.expire",
    queue=TaskQueue.DEFAULT,
    payload=HomeTaskPayload,
    deadline=timedelta(minutes=5),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
PERIODIC_JOBS: Final = (PeriodicJob(EXPIRE_RESERVATIONS, every=timedelta(days=1)),)


def task_handlers(expiry: ExpireReservations) -> tuple[TaskHandler[Any], ...]:
    """The reservation sweep of every home."""

    async def expire(payload: HomeTaskPayload) -> None:
        await expiry.run(payload.home)

    return (TaskHandler(EXPIRE_RESERVATIONS, expire),)
