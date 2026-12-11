"""Whether the database answers and its schema fits this code (ADR 0094).

At start the database is checked. A schema behind the code stops the start: the release
skipped a migration. A schema newer than the code passes: a later release migrated it, and
migrations only expand the schema, so the previous image can be rolled back to (§17, F1-D7).
A database out of reach does not stop the start (§13.2, F1-D8): transactions are refused
with 503, and the check is repeated before the first transaction once it may have come back.
"""

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

import structlog
from sqlalchemy import exc, text
from sqlalchemy.ext.asyncio import AsyncEngine

from gorbusha.core.db.engines import Databases
from gorbusha.core.db.errors import (
    RETRY_AFTER_SECONDS,
    DatabaseUnavailableError,
    connection_failure,
)
from gorbusha.core.db.metrics import DatabaseMetrics
from gorbusha.core.db.migrations import MigrationHistory, RevisionState

REVISION_STATEMENT: Final = text("SELECT version_num FROM alembic_version")
UNDEFINED_TABLE: Final = "42P01"
DATABASE_VARIABLE: Final = "DATABASE_URL"
log = structlog.stdlib.get_logger(__name__)


class DatabaseState(StrEnum):
    """Where the check of the database stands."""

    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    UNREACHABLE = "unreachable"
    BEHIND = "behind"


RETRIED_STATES: Final = frozenset({DatabaseState.UNVERIFIED, DatabaseState.UNREACHABLE})


@dataclass(frozen=True, slots=True)
class DatabaseCheck:
    """What the check of the database found."""

    state: DatabaseState
    revision: str | None = None
    failure: str | None = None

    def describe(self) -> str:
        """One line for the start log, naming the variable of the address."""
        match self.state:
            case DatabaseState.VERIFIED:
                return f"{DATABASE_VARIABLE}: ревизия {self.revision}"
            case DatabaseState.UNVERIFIED:
                return f"{DATABASE_VARIABLE}: база ещё не проверена"
            case DatabaseState.UNREACHABLE:
                return f"{DATABASE_VARIABLE}: база недоступна: {self.failure}"
            case DatabaseState.BEHIND:
                found = self.revision or "нет ревизии"
                return (
                    f"{DATABASE_VARIABLE}: схема отстаёт от кода ({found}); "
                    "нужна `gorbusha migrate`"
                )


class DatabaseMisconfiguredError(Exception):
    """The database's schema is behind the code; the process must not start."""

    def __init__(self, check: DatabaseCheck) -> None:
        self.check = check
        super().__init__("База не подходит процессу:\n" + check.describe())


async def check_database(engine: AsyncEngine, history: MigrationHistory) -> DatabaseCheck:
    """Read the revision through the application's own pool."""
    try:
        async with engine.connect() as connection:
            revision = (await connection.execute(REVISION_STATEMENT)).scalar_one_or_none()
    except exc.ProgrammingError as error:
        if getattr(error.orig, "sqlstate", None) != UNDEFINED_TABLE:
            raise
        return DatabaseCheck(DatabaseState.BEHIND)
    except (exc.OperationalError, exc.TimeoutError) as error:
        return DatabaseCheck(DatabaseState.UNREACHABLE, failure=connection_failure(error))
    revision_state = history.state_of(revision)
    if revision_state is RevisionState.BEHIND:
        return DatabaseCheck(DatabaseState.BEHIND, revision=revision)
    if revision_state is RevisionState.NEWER:
        log.warning("Схема базы новее кода: работает предыдущий образ", revision=revision)
    return DatabaseCheck(DatabaseState.VERIFIED, revision=revision)


class DatabaseGate:
    """Lets transactions in only after the database has been verified."""

    def __init__(
        self,
        databases: Databases,
        history: MigrationHistory,
        metrics: DatabaseMetrics,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._databases = databases
        self._history = history
        self._metrics = metrics
        self._clock = clock
        self._state = DatabaseState.UNVERIFIED
        self._next_attempt = 0.0
        self._lock = asyncio.Lock()

    async def verify_at_start(self) -> DatabaseCheck:
        """Check the database; raise if its schema is behind the code."""
        check = await self._check()
        if check.state is DatabaseState.BEHIND:
            raise DatabaseMisconfiguredError(check)
        return check

    def is_closed(self) -> bool:
        """Whether the check found a schema behind the code."""
        return self._state is DatabaseState.BEHIND

    async def ensure_open(self) -> None:
        """Return when verified; otherwise check again or refuse with 503."""
        if self._verified():
            return
        async with self._lock:
            # Другой вызов мог проверить базу, пока этот ждал блокировки.
            if self._verified():
                return
            if self._state in RETRIED_STATES and self._clock() >= self._next_attempt:
                await self._check()
            if not self._verified():
                self._metrics.count_unavailable("unverified")
                raise DatabaseUnavailableError

    def _verified(self) -> bool:
        return self._state is DatabaseState.VERIFIED

    async def _check(self) -> DatabaseCheck:
        check = await check_database(self._databases.engine(), self._history)
        self._state = check.state
        self._metrics.record_state(check.state.value)
        if check.state is DatabaseState.UNREACHABLE:
            self._next_attempt = self._clock() + RETRY_AFTER_SECONDS
            log.warning("База не проверена: недоступна", failure=check.failure)
        elif check.state is DatabaseState.BEHIND:
            # База закрыта до перезапуска: в ней нельзя ни читать, ни писать.
            log.critical("База закрыта: схема отстаёт от кода", problem=check.describe())
        return check
