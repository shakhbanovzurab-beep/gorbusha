"""The catalog tasks: price lists, listings and exports on the bulk queue (G1.2)."""

from datetime import timedelta
from typing import Final, Protocol
from uuid import UUID

from gorbusha.core.tasks.declaration import NO_RETRY, RETRY_TRANSIENT, TaskDeclaration, TaskKind
from gorbusha.core.tasks.payloads import ScopedTaskPayload, TaskPayload
from gorbusha.core.tasks.queues import TaskQueue


class ParsePriceListPayload(ScopedTaskPayload):
    """The price list to parse in its account's scope."""

    price_list_id: UUID
    file_key: str


PARSE_PRICE_LIST: Final = TaskDeclaration(
    name="catalog.parse_price_list",
    queue=TaskQueue.BULK,
    payload=ParsePriceListPayload,
    deadline=timedelta(minutes=30),
    retry=RETRY_TRANSIENT,
)


class RecomputePayload(ScopedTaskPayload):
    """The markup scope whose listings to rebuild."""

    markup_scope: str
    target: str | None = None


RECOMPUTE_LISTINGS: Final = TaskDeclaration(
    name="catalog.recompute_listings",
    queue=TaskQueue.BULK,
    payload=RecomputePayload,
    deadline=timedelta(minutes=30),
    retry=RETRY_TRANSIENT,
)


class BuildExportPayload(ScopedTaskPayload):
    """The export job to build."""

    export_id: UUID


BUILD_EXPORT: Final = TaskDeclaration(
    name="catalog.build_export",
    queue=TaskQueue.BULK,
    payload=BuildExportPayload,
    deadline=timedelta(minutes=30),
    retry=RETRY_TRANSIENT,
)


RECOVER_JOBS: Final = TaskDeclaration(
    name="catalog.recover_jobs",
    queue=TaskQueue.BULK,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=2),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)


class CatalogTaskSender(Protocol):
    """Queues catalog tasks: the process's `TaskSender` or a test double."""

    async def send[P: TaskPayload](self, task: TaskDeclaration[P], payload: P) -> str:
        """Queue the task; a refused queue raises `TaskQueueUnavailableError`."""
        ...


ParseTaskSender = CatalogTaskSender
