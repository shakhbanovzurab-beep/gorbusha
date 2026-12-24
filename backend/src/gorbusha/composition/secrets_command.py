"""`gorbusha secrets renew`: the key pass on demand, when `FERNET_KEY` changes (ADR 0127).

The command opens only the database. Exit code 0 means every stored secret opens with the
active key alone, so the old key may be removed from `FERNET_KEYS_PREVIOUS`; anything else
means it must stay. A repeat is safe: it renews only what an earlier pass missed.
"""

from collections.abc import Mapping
from contextlib import AsyncExitStack
from typing import Final

import structlog

from gorbusha.composition.features import FEATURES
from gorbusha.composition.key_pass import key_pass
from gorbusha.composition.startup import load_process_settings
from gorbusha.core.config.loading import Settings
from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.db.database_checks import DatabaseGate, DatabaseState
from gorbusha.core.db.engines import Databases
from gorbusha.core.db.errors import DatabaseUnavailableError
from gorbusha.core.db.metrics import DatabaseMetrics
from gorbusha.core.db.migrations import MigrationHistory
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.observability.logs import configure_logging
from gorbusha.core.observability.metrics import ObservabilityMetrics, build_metrics_registry

EXIT_OK: Final = 0
EXIT_FAILED: Final = 1
log = structlog.stdlib.get_logger(__name__)


async def run_renew_secrets(environ: Mapping[str, str]) -> int:
    """Renew every stored secret; return the exit code."""
    role = ProcessRole.SECRETS
    settings = load_process_settings(environ, role, FEATURES)
    if settings is None:
        return EXIT_FAILED
    metrics = ObservabilityMetrics(build_metrics_registry())
    pipeline = configure_logging(settings.observability, role, metrics)
    try:
        if settings.crypto.fernet_key is None:
            log.error("Перешифровка не начата: FERNET_KEY не задан")
            return EXIT_FAILED
        async with AsyncExitStack() as stack:
            return await _renewed(settings, stack)
    except DatabaseUnavailableError:
        log.error("Перешифровка прервана: база недоступна; прежний ключ не убирайте")
        return EXIT_FAILED
    finally:
        pipeline.close()


async def _renewed(settings: Settings, stack: AsyncExitStack) -> int:
    registry = build_metrics_registry()
    databases = Databases.create(settings.database.database_url, ProcessRole.SECRETS)
    stack.push_async_callback(databases.dispose)
    metrics = DatabaseMetrics(registry)
    gate = DatabaseGate(databases, MigrationHistory.load(), metrics)
    check = await gate.verify_at_start()
    if check.state is not DatabaseState.VERIFIED:
        log.error("Перешифровка не начата: база недоступна", state=check.state.value)
        return EXIT_FAILED
    transactions = Transactions(databases, gate, metrics)
    result = await key_pass(settings, transactions, registry, FEATURES).run()
    if not result.complete:
        log.error("Прежний ключ убирать нельзя: перешифрованы не все секреты; повторите команду")
        return EXIT_FAILED
    log.info("Все секреты открываются активным ключом: прежний ключ можно убрать")
    return EXIT_OK
