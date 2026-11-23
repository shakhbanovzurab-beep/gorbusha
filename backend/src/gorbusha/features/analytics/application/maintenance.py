"""The maintenance port's implementation: rebuild a range, reconcile it, combine the ecosystem."""

from datetime import UTC, date, datetime, timedelta

from gorbusha.core.kernel.business_calendar import BusinessCalendar
from gorbusha.core.kernel.homes import Home
from gorbusha.features.analytics.application.ecosystem_projection import EcosystemProjector
from gorbusha.features.analytics.application.projection import AnalyticsProjector
from gorbusha.features.analytics.application.reconcile import AnalyticsReconciler
from gorbusha.features.analytics.contracts.maintenance import AnalyticsMaintenance


class AnalyticsMaintenanceService(AnalyticsMaintenance):
    """Runs the projection, the reconciliation and the ecosystem rebuild for a command."""

    def __init__(
        self,
        projector: AnalyticsProjector,
        ecosystem: EcosystemProjector,
        reconciler: AnalyticsReconciler,
        business: BusinessCalendar,
    ) -> None:
        self._projector = projector
        self._ecosystem = ecosystem
        self._reconciler = reconciler
        self._business = business

    async def rebuild(self, home: Home, days: int) -> int:
        start, today = self._window(days)
        await self._projector.rebuild_range(home, start, today)
        return await self._reconciler.reconcile_range(home, days)

    async def rebuild_ecosystem(self, days: int) -> None:
        start, today = self._window(days)
        await self._ecosystem.rebuild_range(start, today)

    def _window(self, days: int) -> tuple[date, date]:
        today = self._business.date_of(datetime.now(UTC))
        return today - timedelta(days=days - 1), today
