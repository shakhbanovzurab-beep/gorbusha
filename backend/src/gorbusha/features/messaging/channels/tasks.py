"""Messaging's ticks: deleted attachments go back to files (G4.3); stored bodies follow the
at-rest setting and are re-encrypted on key rotation (ADR 0099); calls nobody answered or
holds are ended (ADR 0112)."""

from datetime import timedelta
from typing import Any, Final

from gorbusha.core.schedule.jobs import DueRowSource, PeriodicJob
from gorbusha.core.tasks.declaration import NO_RETRY, TaskDeclaration, TaskHandler, TaskKind
from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.messaging.application.attachment_releases import (
    TICK_EVERY,
    MessageAttachmentReleases,
)
from gorbusha.features.messaging.application.calls import Calls
from gorbusha.features.messaging.application.seal_sweep import SealSweep


def _tick(
    name: str, deadline: timedelta, queue: TaskQueue = TaskQueue.BULK
) -> TaskDeclaration[ScopedTaskPayload]:
    return TaskDeclaration(
        name=name,
        queue=queue,
        payload=ScopedTaskPayload,
        deadline=deadline,
        retry=NO_RETRY,
        kind=TaskKind.TICK,
    )


RELEASE_ATTACHMENTS: Final = _tick("messaging.release_attachments", timedelta(minutes=10))
SEAL_BODIES: Final = _tick("messaging.seal_bodies", timedelta(minutes=10))
ROTATE_SEALED: Final = _tick("messaging.rotate_sealed", timedelta(minutes=60))
# Пропущенный звонок виден через секунды после того, как перестал звонить.
SWEEP_CALLS: Final = _tick("messaging.sweep_calls", timedelta(seconds=30), queue=TaskQueue.CRITICAL)
PURGE_CALLS: Final = _tick("messaging.purge_calls", timedelta(minutes=10))
DUE_SOURCES: Final = (DueRowSource(SWEEP_CALLS, every=timedelta(seconds=5)),)
PERIODIC_JOBS: Final = (
    PeriodicJob(PURGE_CALLS, every=timedelta(days=1)),
    PeriodicJob(RELEASE_ATTACHMENTS, every=TICK_EVERY),
    PeriodicJob(SEAL_BODIES, every=timedelta(minutes=5)),
    PeriodicJob(ROTATE_SEALED, every=timedelta(days=7)),
)


def task_handlers(
    releases: MessageAttachmentReleases, sweep: SealSweep, calls: Calls
) -> tuple[TaskHandler[Any], ...]:
    """The handlers of messaging's tasks in this process."""

    async def release_attachments(payload: ScopedTaskPayload) -> None:
        await releases.drain()

    async def seal_bodies(payload: ScopedTaskPayload) -> None:
        await sweep.converge()

    async def rotate_sealed(payload: ScopedTaskPayload) -> None:
        await sweep.rotate()

    async def sweep_calls(payload: ScopedTaskPayload) -> None:
        await calls.sweep()

    async def purge_calls(payload: ScopedTaskPayload) -> None:
        await calls.purge()

    return (
        TaskHandler(SWEEP_CALLS, sweep_calls),
        TaskHandler(PURGE_CALLS, purge_calls),
        TaskHandler(RELEASE_ATTACHMENTS, release_attachments),
        TaskHandler(SEAL_BODIES, seal_bodies),
        TaskHandler(ROTATE_SEALED, rotate_sealed),
    )
