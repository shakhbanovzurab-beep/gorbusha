"""The slice's daily tasks: Jev's zero-retention check (ADR 0069 DL-D1, plan §1.4) and the
reliability pass (DL-D7, step 8b).

The check reads OpenRouter's zero-data-retention list and the endpoints of the model in force and
keeps the answer for three days. A read that fails keeps the last answer: three failed days
in a row let it expire, and the points run their rules until a read succeeds again. The pass
counts the database's last two full days into the database's reliability rows; it is idempotent, so
a run lost or repeated changes nothing the next one would not.
"""

from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Final

import httpx
import structlog

from gorbusha.core.ai.adapters.openrouter_endpoints import zero_retention
from gorbusha.core.schedule.jobs import PeriodicJob
from gorbusha.core.tasks.declaration import NO_RETRY, TaskDeclaration, TaskHandler, TaskKind
from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.decisions.application.reliability import ReliabilityPass
from gorbusha.features.decisions.infrastructure.provider_terms import ProviderTerms

CHECK_ZERO_RETENTION: Final = TaskDeclaration(
    name="decisions.check_zero_retention",
    queue=TaskQueue.DEFAULT,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=2),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
COUNT_RELIABILITY: Final = TaskDeclaration(
    name="decisions.count_reliability",
    queue=TaskQueue.DEFAULT,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=10),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
PERIODIC_JOBS: Final = (
    PeriodicJob(CHECK_ZERO_RETENTION, every=timedelta(days=1)),
    PeriodicJob(COUNT_RELIABILITY, every=timedelta(days=1)),
)
log = structlog.stdlib.get_logger(__name__)


def zero_retention_check(
    client: httpx.AsyncClient, terms: ProviderTerms, model_in_force: Callable[[], Awaitable[str]]
) -> TaskHandler[ScopedTaskPayload]:
    """The daily check bound to the process's HTTP client."""

    async def check(_payload: ScopedTaskPayload) -> None:
        model = await model_in_force()
        try:
            endpoints = await zero_retention(client, model)
        except httpx.HTTPError as error:
            log.warning(
                "Список нулевого хранения OpenRouter не прочитан", error=type(error).__name__
            )
            return
        await terms.record(model, endpoints)
        if endpoints:
            log.info("Эндпоинты Jev с нулевым хранением", model=model, endpoints=list(endpoints))
        else:
            log.error(
                "У модели решений нет эндпоинта с нулевым хранением: решают правила", model=model
            )

    return TaskHandler(CHECK_ZERO_RETENTION, check)


def reliability_count(counting: ReliabilityPass) -> TaskHandler[ScopedTaskPayload]:
    """The daily pass of the database."""

    async def count(payload: ScopedTaskPayload) -> None:
        await counting.run()

    return TaskHandler(COUNT_RELIABILITY, count)
