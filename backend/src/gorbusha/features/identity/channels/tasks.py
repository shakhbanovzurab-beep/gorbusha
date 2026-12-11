"""Identity's periodic tasks: the sweeps behind registration (identity plan §3.6).

The hourly directory check settles the stale claims first, so a claim the 5-minute sweep
has not reached yet is never counted as an address without an account (inv-1).
"""

from datetime import timedelta
from typing import Any, Final

from prometheus_client import CollectorRegistry

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.schedule.jobs import PeriodicJob
from gorbusha.core.tasks.declaration import NO_RETRY, TaskDeclaration, TaskHandler, TaskKind
from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.identity.application.directory_check import DirectoryCheck
from gorbusha.features.identity.application.sweeps import (
    CLAIMS_PER_SWEEP,
    purge_pending,
    purge_sessions,
    settle_claims,
)
from gorbusha.features.identity.infrastructure.directory import Directory

PURGE_PENDING: Final = TaskDeclaration(
    name="identity.purge_pending",
    queue=TaskQueue.BULK,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=2),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
SETTLE_CLAIMS: Final = TaskDeclaration(
    name="identity.settle_claims",
    queue=TaskQueue.DEFAULT,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=2),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
PURGE_SESSIONS: Final = TaskDeclaration(
    name="identity.purge_sessions",
    queue=TaskQueue.BULK,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=5),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
CHECK_DIRECTORY: Final = TaskDeclaration(
    name="identity.check_directory",
    queue=TaskQueue.BULK,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=10),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
PERIODIC_JOBS: Final = (
    PeriodicJob(PURGE_PENDING, every=timedelta(minutes=10)),
    PeriodicJob(SETTLE_CLAIMS, every=timedelta(minutes=5)),
    PeriodicJob(PURGE_SESSIONS, every=timedelta(days=1)),
    PeriodicJob(CHECK_DIRECTORY, every=timedelta(hours=1)),
)


def task_handlers(
    transactions: Transactions, directory: Directory, registry: CollectorRegistry
) -> tuple[TaskHandler[Any], ...]:
    """The sweeps bound to the process, the directory check with its gauge."""
    check = DirectoryCheck(transactions, registry)

    async def purge(payload: ScopedTaskPayload) -> None:
        await purge_pending(transactions)

    async def settle(_payload: ScopedTaskPayload) -> None:
        await settle_claims(transactions, directory)

    async def purge_ended(payload: ScopedTaskPayload) -> None:
        await purge_sessions(transactions)

    async def check_directory(_payload: ScopedTaskPayload) -> None:
        while await settle_claims(transactions, directory) == CLAIMS_PER_SWEEP:
            continue
        await check.run()

    return (
        TaskHandler(PURGE_PENDING, purge),
        TaskHandler(SETTLE_CLAIMS, settle),
        TaskHandler(PURGE_SESSIONS, purge_ended),
        TaskHandler(CHECK_DIRECTORY, check_directory),
    )
