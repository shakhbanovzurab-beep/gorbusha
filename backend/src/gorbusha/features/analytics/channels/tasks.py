"""Analytics' scheduled rebuilds (G6.1): pending days and the nightly window."""

from datetime import UTC, datetime, timedelta
from typing import Any, Final

import structlog

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.schedule.jobs import PeriodicJob
from gorbusha.core.tasks.declaration import NO_RETRY, TaskDeclaration, TaskHandler, TaskKind
from gorbusha.core.tasks.payloads import HomeTaskPayload
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.analytics.application.pending import clear_pending, pending_days
from gorbusha.features.analytics.application.projection import AnalyticsProjector

NIGHTLY_DAYS = 30
PENDING_LIMIT = 10
log = structlog.stdlib.get_logger(__name__)

REFRESH_PENDING: Final = TaskDeclaration(
    name="analytics.pending.refresh",
    queue=TaskQueue.DEFAULT,
    payload=HomeTaskPayload,
    deadline=timedelta(minutes=5),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
REBUILD_NIGHTLY: Final = TaskDeclaration(
    name="analytics.rebuild.nightly",
    queue=TaskQueue.BULK,
    payload=HomeTaskPayload,
    deadline=timedelta(minutes=30),
    retry=NO_RETRY,
    kind=TaskKind.TICK,
)
PERIODIC_JOBS: Final = (
    PeriodicJob(REFRESH_PENDING, every=timedelta(minutes=1)),
    PeriodicJob(REBUILD_NIGHTLY, every=timedelta(days=1)),
)


class AnalyticsRebuild:
    """Consumes pending days and rebuilds the nightly window from source."""

    def __init__(
        self,
        transactions: HomeTransactions,
        projector: AnalyticsProjector,
        business: BusinessCalendar,
    ) -> None:
        self._transactions = transactions
        self._projector = projector
        self._business = business

    async def refresh(self, home: Home) -> int:
        """Rebuild every pending day of the home; how many days were rebuilt."""
        async with self._transactions.begin(TenancyScope(home)) as session:
            markers = await pending_days(session, limit=PENDING_LIMIT)
        rebuilt = 0
        for marker in markers:
            try:
                await self._projector.rebuild_day(home, marker.day)
            except Exception:
                log.exception(
                    "День аналитики не пересобран", home=home.value, day=marker.day.isoformat()
                )
                continue
            async with self._transactions.begin(TenancyScope(home)) as session:
                await clear_pending(session, marker)
            rebuilt += 1
        return rebuilt

    async def nightly(self, home: Home) -> int:
        """Rebuild the last nights; a source that changed without an event lands here too."""
        today = self._business.date_of(datetime.now(UTC))
        results = await self._projector.rebuild_range(
            home, today - timedelta(days=NIGHTLY_DAYS - 1), today
        )
        return len(results)


def task_handlers(rebuild: AnalyticsRebuild) -> tuple[TaskHandler[Any], ...]:
    """The pending sweep and the nightly rebuild of every home."""

    async def refresh(payload: HomeTaskPayload) -> None:
        await rebuild.refresh(payload.home)

    async def nightly(payload: HomeTaskPayload) -> None:
        await rebuild.nightly(payload.home)

    return (
        TaskHandler(REFRESH_PENDING, refresh),
        TaskHandler(REBUILD_NIGHTLY, nightly),
    )
