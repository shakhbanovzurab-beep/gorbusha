"""The key pass as a weekly tick, registered in every role (§14 rule 9)."""

from datetime import timedelta
from typing import Any, Final

from gorbusha.core.crypto.reencryption import SecretReencryption
from gorbusha.core.schedule.jobs import PeriodicJob
from gorbusha.core.tasks.declaration import NO_RETRY, TaskDeclaration, TaskHandler, TaskKind
from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.core.tasks.queues import TaskQueue

RENEW_SECRETS: Final = TaskDeclaration(
    name="crypto.renew_secrets",
    queue=TaskQueue.BULK,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=60),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
RENEW_SECRETS_JOB: Final = PeriodicJob(RENEW_SECRETS, timedelta(days=7))


def secret_task_handlers(reencryption: SecretReencryption) -> list[TaskHandler[Any]]:
    """The key pass bound to the process."""

    async def renew_secrets(payload: ScopedTaskPayload) -> None:
        await reencryption.run()

    return [TaskHandler(RENEW_SECRETS, renew_secrets)]
