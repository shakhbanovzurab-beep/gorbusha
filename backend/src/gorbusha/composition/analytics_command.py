"""`gorbusha analytics rebuild --days N`: rebuild the dashboards and reconcile them (G6.5).

The command opens the platform of a one-shot process — the database, the slices and their
ports — then rebuilds the last N business days, reconciles each against orders and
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
from gorbusha.features.analytics.contracts.maintenance import ANALYTICS_MAINTENANCE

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
        maintenance = platform.services.ports.get(ANALYTICS_MAINTENANCE)
        drifted = await maintenance.rebuild(days)
        log.info(
            "Витрина пересобрана",
            days=days,
            since=start.isoformat(),
            drifted=drifted,
        )
        await maintenance.rebuild_ecosystem(days)
    return EXIT_OK
