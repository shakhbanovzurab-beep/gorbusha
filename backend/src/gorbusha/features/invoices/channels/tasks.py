"""The daily sweep of expired invoice snapshots."""

from datetime import timedelta
from typing import Any, Final

from gorbusha.core.schedule.jobs import PeriodicJob
from gorbusha.core.tasks.declaration import NO_RETRY, TaskDeclaration, TaskHandler, TaskKind
from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.invoices.application.links import InvoiceLinkStore

PURGE_INVOICES: Final = TaskDeclaration(
    name="invoices.purge",
    queue=TaskQueue.BULK,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=10),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
PERIODIC_JOBS: Final = (PeriodicJob(PURGE_INVOICES, every=timedelta(hours=6)),)


def task_handlers(links: InvoiceLinkStore) -> tuple[TaskHandler[Any], ...]:
    """Bind the purge handler to the process."""

    async def purge(_payload: ScopedTaskPayload) -> None:
        await links.purge()

    return (TaskHandler(PURGE_INVOICES, purge),)
