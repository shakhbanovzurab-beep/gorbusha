"""`gorbusha analytics rebuild --days N`: rebuild the dashboards and reconcile them (G6.5).

The command opens the platform of a one-shot process — both homes, the slices and their
ports — then rebuilds the last N business days per home, reconciles each against orders and
sales, and rebuilds the operator's combined ecosystem days.
"""

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Final

import structlog

from gorbusha.composition.features import FEATURES
from gorbusha.composition.platform import open_platform
from gorbusha.composition.startup import load_process_settings
from gorbusha.composition.telemetry import open_telemetry
from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.kernel.homes import Home
from gorbusha.features.analytics.application.ecosystem_projection import EcosystemProjector
from gorbusha.features.analytics.application.projection import AnalyticsProjector
from gorbusha.features.analytics.application.reconcile import AnalyticsReconciler, ReconcilerParts
from gorbusha.features.analytics.infrastructure.metrics import AnalyticsMetrics

EXIT_OK: Final = 0
EXIT_FAILED: Final = 1
log = structlog.stdlib.get_logger(__name__)


async def run_analytics_rebuild(environ: Mapping[str, str], days: int) -> int:
    """Rebuild and reconcile the last `days`; return the exit code."""
    role = ProcessRole.ANALYTICS
    settings = load_process_settings(environ, role, FEATURES)
    if settings is None:
        return EXIT_FAILED
    today = settings.calendar.business.date_of(datetime.now(UTC))
    start = today - timedelta(days=days - 1)
    async with (
        open_telemetry(settings, role) as telemetry,
        open_platform(settings, role, telemetry, FEATURES) as platform,
    ):
        services = platform.services
        business = settings.calendar.business
        projector = AnalyticsProjector(services.transactions, services.ports, business)
        for home in Home:
            results = await projector.rebuild_range(home, start, today)
            drifted = await AnalyticsReconciler(
                services.transactions,
                services.ports,
                ReconcilerParts(projector, services.outbox, AnalyticsMetrics(services.registry)),
                business,
            ).reconcile_range(home, days)
            log.info(
                "Витрина пересобрана",
                home=home.value,
                days=len(results),
                accounts=sum(result.accounts for result in results),
                drifted=drifted,
            )
        ecosystem = EcosystemProjector(services.transactions, services.ports, business)
        await ecosystem.rebuild_range(start, today)
    return EXIT_OK
