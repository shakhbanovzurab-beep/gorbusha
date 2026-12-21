"""The store's price-list import as a task on the bulk queue (2026-12-12)."""

from datetime import timedelta
from typing import Final, Protocol
from uuid import UUID

from gorbusha.core.tasks.declaration import RETRY_TRANSIENT, TaskDeclaration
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


class InventoryTaskSender(Protocol):
    """Queues inventory tasks: the process's `TaskSender` or a test double."""

    async def send[P: TaskPayload](self, task: TaskDeclaration[P], payload: P) -> str:
        """Queue the task; a refused queue raises `TaskQueueUnavailableError`."""
        ...
