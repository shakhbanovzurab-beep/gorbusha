"""Messaging's tick: giving deleted attachments back to files (G4.3)."""

from datetime import timedelta
from typing import Any, Final

from gorbusha.core.schedule.jobs import PeriodicJob
from gorbusha.core.tasks.declaration import NO_RETRY, TaskDeclaration, TaskHandler, TaskKind
from gorbusha.core.tasks.payloads import HomeTaskPayload
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.messaging.application.attachment_releases import (
    TICK_EVERY,
    MessageAttachmentReleases,
)

RELEASE_ATTACHMENTS: Final = TaskDeclaration(
    name="messaging.release_attachments",
    queue=TaskQueue.BULK,
    payload=HomeTaskPayload,
    deadline=timedelta(minutes=10),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
PERIODIC_JOBS: Final = (PeriodicJob(RELEASE_ATTACHMENTS, every=TICK_EVERY),)


def task_handlers(releases: MessageAttachmentReleases) -> tuple[TaskHandler[Any], ...]:
    """The handlers of messaging's tasks in this process."""

    async def release_attachments(payload: HomeTaskPayload) -> None:
        await releases.drain(payload.home)

    return (TaskHandler(RELEASE_ATTACHMENTS, release_attachments),)
