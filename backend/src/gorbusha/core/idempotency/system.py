"""The purge task of the effect keys: a tick once a day, in every role (§14 rule 9)."""

from datetime import timedelta
from typing import Any, Final

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.idempotency.metrics import EffectKeyMetrics
from gorbusha.core.idempotency.purge import EffectKeyPurge
from gorbusha.core.tasks.declaration import NO_RETRY, TaskDeclaration, TaskHandler, TaskKind
from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.core.tasks.queues import TaskQueue

PURGE_KEYS_EVERY: Final = timedelta(days=1)
PURGE_EFFECT_KEYS: Final = TaskDeclaration(
    name="idempotency.purge_keys",
    queue=TaskQueue.BULK,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=10),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)


def effect_key_task_handlers(
    transactions: Transactions, metrics: EffectKeyMetrics
) -> list[TaskHandler[Any]]:
    """The purge task bound to the process."""
    purge = EffectKeyPurge(transactions, metrics)

    async def purge_keys(payload: ScopedTaskPayload) -> None:
        await purge.purge()

    return [TaskHandler(PURGE_EFFECT_KEYS, purge_keys)]
