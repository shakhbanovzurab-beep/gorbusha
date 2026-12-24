"""The slice's tasks on the bulk queue: price-list imports and filing the suppliers' goods."""

from datetime import timedelta
from typing import Final, Protocol
from uuid import UUID

from gorbusha.core.schedule.jobs import PeriodicJob
from gorbusha.core.tasks.declaration import NO_RETRY, RETRY_TRANSIENT, TaskDeclaration, TaskKind
from gorbusha.core.tasks.payloads import ScopedTaskPayload, TaskPayload
from gorbusha.core.tasks.queues import TaskQueue


class ImportPriceListPayload(ScopedTaskPayload):
    """The upload to read into the store's products, and the job that reports it."""

    job_id: UUID | None = None
    price_list_id: UUID | None = None
    object_key: str
    filename: str
    replace: bool = False


IMPORT_PRICE_LIST: Final = TaskDeclaration(
    name="inventory.import_price_list",
    queue=TaskQueue.BULK,
    payload=ImportPriceListPayload,
    deadline=timedelta(minutes=30),
    retry=RETRY_TRANSIENT,
)


RECOVER_IMPORTS: Final = TaskDeclaration(
    name="inventory.recover_imports",
    queue=TaskQueue.BULK,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=2),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)

SORT_SUPPLY: Final = TaskDeclaration(
    name="inventory.sort_supply",
    queue=TaskQueue.BULK,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=20),
    retry=RETRY_TRANSIENT,
)
FIND_UNSORTED: Final = TaskDeclaration(
    name="inventory.find_unsorted_supply",
    queue=TaskQueue.BULK,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=2),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
PERIODIC_JOBS: Final = (
    PeriodicJob(RECOVER_IMPORTS, every=timedelta(minutes=10)),
    PeriodicJob(FIND_UNSORTED, every=timedelta(minutes=10)),
)


class InventoryTaskSender(Protocol):
    """Queues inventory tasks: the process's `TaskSender` or a test double."""

    async def send[P: TaskPayload](self, task: TaskDeclaration[P], payload: P) -> str:
        """Queue the task; a refused queue raises `TaskQueueUnavailableError`."""
        ...
