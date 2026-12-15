"""Mail's tasks: Leo reads one message; a sweep requeues readings that never ran (ADR 0100).

A reading is idempotent (a ready one is not made again), so its task retries transient
failures. The sweep, every 10 minutes, finds readings left pending for more than 5 minutes —
a queue that was down, a worker that stopped — and queues them again.
"""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any, Final
from uuid import UUID

from sqlalchemy import select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.observability.log_context import LogFields
from gorbusha.core.schedule.jobs import PeriodicJob
from gorbusha.core.tasks.declaration import (
    NO_RETRY,
    RETRY_TRANSIENT,
    TaskDeclaration,
    TaskHandler,
    TaskKind,
)
from gorbusha.core.tasks.payloads import ScopedTaskPayload, TaskPayload
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.core.tasks.sender import TaskSender
from gorbusha.features.mail.application.leo_reading import LeoReading
from gorbusha.features.mail.infrastructure.reading_records import Reading

SWEEP_BATCH: Final = 200
STALE: Final = timedelta(minutes=5)


class ReadPayload(TaskPayload):
    """The message Leo reads."""

    org_id: UUID
    message_id: UUID

    def log_fields(self) -> LogFields:
        """The account in the run's log lines; the message id stays out of the bounded keys."""
        return {"org_id": self.org_id}


READ_MESSAGE: Final = TaskDeclaration(
    name="mail.read_message",
    queue=TaskQueue.DEFAULT,
    payload=ReadPayload,
    deadline=timedelta(minutes=2),
    retry=RETRY_TRANSIENT,
)
SWEEP_READINGS: Final = TaskDeclaration(
    name="mail.sweep_readings",
    queue=TaskQueue.DEFAULT,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=5),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
PERIODIC_JOBS: Final = (PeriodicJob(SWEEP_READINGS, every=timedelta(minutes=10)),)


def enqueuer(tasks: TaskSender) -> Callable[[UUID, UUID], Awaitable[None]]:
    """Queue one reading."""

    async def enqueue(org_id: UUID, message_id: UUID) -> None:
        await tasks.send(READ_MESSAGE, ReadPayload(org_id=org_id, message_id=message_id))

    return enqueue


def task_handlers(
    reading: LeoReading, transactions: Transactions, tasks: TaskSender
) -> tuple[TaskHandler[Any], ...]:
    """The handlers of mail's tasks in this process."""

    async def read_message(payload: ReadPayload) -> None:
        await reading.read(payload.org_id, payload.message_id)

    async def sweep_readings(payload: ScopedTaskPayload) -> None:
        del payload
        before = datetime.now(UTC) - STALE
        async with transactions.begin(TenancyScope(), read_only=True, sweep=True) as session:
            rows = await session.execute(
                select(Reading.org_id, Reading.message_id)
                .where(Reading.status == "pending", Reading.created_at < before)
                .order_by(Reading.created_at)
                .limit(SWEEP_BATCH)
            )
            pending = list(rows)
        for org_id, message_id in pending:
            await tasks.send(READ_MESSAGE, ReadPayload(org_id=org_id, message_id=message_id))

    return (TaskHandler(READ_MESSAGE, read_message), TaskHandler(SWEEP_READINGS, sweep_readings))
