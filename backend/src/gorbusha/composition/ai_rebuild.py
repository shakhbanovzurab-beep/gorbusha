"""`gorbusha ai rebuild-spend-counters`: the spend counters summed again from the cost rows.

Run at cutover (DATA_MAPPING E-3) and after Valkey came back empty (F6-D8). The command
opens the database over the application role, checks them as a process start does, reads
the rows and rewrites the counters; out of reach stops it before anything is written.
"""

from collections.abc import Mapping
from contextlib import AsyncExitStack
from datetime import UTC, datetime
from typing import Final

import structlog

from gorbusha.composition.features import FEATURES
from gorbusha.composition.startup import load_process_settings
from gorbusha.core.ai.spend.rebuild import (
    RebuildBusyError,
    RebuildUnsettledError,
    rebuild_spend_counters,
)
from gorbusha.core.config.loading import Settings
from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.db.database_checks import DatabaseGate, DatabaseState
from gorbusha.core.db.engines import Databases
from gorbusha.core.db.errors import DatabaseUnavailableError
from gorbusha.core.db.metrics import DatabaseMetrics
from gorbusha.core.db.migrations import MigrationHistory
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kv.connection import REDIS_FAILURES, connect_redis
from gorbusha.core.observability.logs import configure_logging
from gorbusha.core.observability.metrics import ObservabilityMetrics, build_metrics_registry

EXIT_OK: Final = 0
EXIT_FAILED: Final = 1
log = structlog.stdlib.get_logger(__name__)


async def run_rebuild(environ: Mapping[str, str]) -> int:
    """Rebuild the counters; return the exit code."""
    role = ProcessRole.AI
    settings = load_process_settings(environ, role, FEATURES)
    if settings is None:
        return EXIT_FAILED
    registry = build_metrics_registry()
    pipeline = configure_logging(settings.observability, role, ObservabilityMetrics(registry))
    try:
        async with AsyncExitStack() as stack:
            return await _rebuilt(settings, stack)
    finally:
        pipeline.close()


async def _rebuilt(settings: Settings, stack: AsyncExitStack) -> int:
    registry = build_metrics_registry()
    databases = Databases.create(settings.database.database_url, ProcessRole.AI)
    stack.push_async_callback(databases.dispose)
    metrics = DatabaseMetrics(registry)
    gate = DatabaseGate(databases, MigrationHistory.load(), metrics)
    check = await gate.verify_at_start()
    if check.state is not DatabaseState.VERIFIED:
        log.error("Пересборка не начата: база недоступна", state=check.state.value)
        return EXIT_FAILED
    valkey = connect_redis(settings.shared_services.valkey_url, "gorbusha-ai-cli")
    stack.push_async_callback(valkey.aclose)
    try:
        await rebuild_spend_counters(
            Transactions(databases, gate, metrics),
            valkey,
            datetime.now(UTC),
            settings.calendar.business,
        )
    except DatabaseUnavailableError:
        log.error("Пересборка прервана: база недоступна")
        return EXIT_FAILED
    except RebuildBusyError:
        log.error("Пересборка не начата: идёт другая пересборка")
        return EXIT_FAILED
    except RebuildUnsettledError:
        log.error("Пересборка не записана: строки поступали быстрее, чем читались")
        return EXIT_FAILED
    except REDIS_FAILURES as error:
        log.error("Пересборка не записана: Valkey недоступен", error_type=type(error).__name__)
        return EXIT_FAILED
    return EXIT_OK
