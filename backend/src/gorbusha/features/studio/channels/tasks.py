"""Studio's tasks: the catalogue's refresh from OpenRouter's list, once a day in the database.

The refresh is a tick: a run lost or repeated changes nothing the next one would not, since
each writes the list's description over the last one and reports a model only when it first
goes missing or first proposes another tier.
"""

from datetime import timedelta
from typing import Final

from gorbusha.core.schedule.jobs import PeriodicJob
from gorbusha.core.tasks.declaration import NO_RETRY, TaskDeclaration, TaskHandler, TaskKind
from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.studio.application.catalogue_refresh import CatalogueRefresh

REFRESH_CATALOGUE: Final = TaskDeclaration(
    name="studio.refresh_catalogue",
    queue=TaskQueue.DEFAULT,
    payload=ScopedTaskPayload,
    deadline=timedelta(minutes=5),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
PERIODIC_JOBS: Final = (PeriodicJob(REFRESH_CATALOGUE, timedelta(days=1)),)


def refresh_tick(refresh: CatalogueRefresh) -> TaskHandler[ScopedTaskPayload]:
    """The refresh, run by the database's tick."""

    async def run(_payload: ScopedTaskPayload) -> None:
        await refresh.refresh()

    return TaskHandler(REFRESH_CATALOGUE, run)
