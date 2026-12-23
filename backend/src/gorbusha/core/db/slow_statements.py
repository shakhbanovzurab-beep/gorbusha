"""How long the statements of a process take, and which of them are slow (§16.5, ADR 0126).

The time is the caller's: the wait for a PgBouncer connection, the server and the network.
A slow statement is counted and logged with its parametrised SQL — placeholders, never
values — so the query to look at is known without the server's own log, which a managed
database does not give. One statement is logged at most once a minute.
"""

import time
from collections.abc import Callable
from typing import Final

import structlog
from prometheus_client import CollectorRegistry, Counter, Histogram
from sqlalchemy import event
from sqlalchemy.engine import Connection, ExceptionContext, ExecutionContext
from sqlalchemy.ext.asyncio import AsyncEngine

from gorbusha.core.db.tracing import operation_name

# Запрос человека делает несколько обращений к базе и должен уложиться в доли секунды.
SLOW_SECONDS: Final = 0.5
LOG_EVERY_SECONDS: Final = 60
LOGGED_TEXT_LIMIT: Final = 1000
# Тексты запросов конечны, но списки IN их множат: словарь не растёт дальше предела.
REMEMBERED_STATEMENTS: Final = 256
BUCKETS: Final = (0.002, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 60)
# Остальные первые слова — редкие служебные: общая метка держит число рядов небольшим.
COUNTED_OPERATIONS: Final = frozenset({"SELECT", "INSERT", "UPDATE", "DELETE", "WITH"})
OTHER: Final = "OTHER"
log = structlog.stdlib.get_logger(__name__)


class SlowStatements:
    """Times every statement of an engine; counts and logs the slow ones."""

    def __init__(
        self, registry: CollectorRegistry, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._clock = clock
        self._logged_at: dict[str, float] = {}
        self._seconds = Histogram(
            "gorbusha_db_statement_seconds",
            "Время выражения базы глазами процесса",
            ("operation",),
            buckets=BUCKETS,
            registry=registry,
        )
        self._slow = Counter(
            "gorbusha_db_slow_statements",
            "Выражения базы дольше полусекунды",
            ("operation",),
            registry=registry,
        )

    def watch(self, engine: AsyncEngine) -> None:
        """Time every statement the engine executes from now on."""
        event.listen(engine.sync_engine, "before_cursor_execute", self._started)
        event.listen(engine.sync_engine, "after_cursor_execute", self._finished)
        event.listen(engine.sync_engine, "handle_error", self._failed)

    def record(self, statement: str, seconds: float) -> None:
        """Count one statement that ended, however it ended."""
        word = operation_name(statement)
        operation = word if word in COUNTED_OPERATIONS else OTHER
        self._seconds.labels(operation=operation).observe(seconds)
        if seconds < SLOW_SECONDS:
            return
        self._slow.labels(operation=operation).inc()
        if self._may_log(statement):
            log.warning(
                "Медленный запрос к базе",
                seconds=round(seconds, 3),
                statement=statement[:LOGGED_TEXT_LIMIT],
            )

    def _may_log(self, statement: str) -> bool:
        now = self._clock()
        last = self._logged_at.get(statement)
        if last is not None and now - last < LOG_EVERY_SECONDS:
            return False
        if len(self._logged_at) >= REMEMBERED_STATEMENTS:
            self._logged_at.clear()
        self._logged_at[statement] = now
        return True

    def _started(
        self,
        connection: Connection,
        _cursor: object,
        _statement: str,
        _parameters: object,
        _context: ExecutionContext | None,
        _executemany: object,
    ) -> None:
        # Ключ — сам замер: у другого замера того же движка своё начало.
        connection.info[self] = self._clock()

    def _finished(
        self,
        connection: Connection,
        _cursor: object,
        statement: str,
        _parameters: object,
        _context: ExecutionContext | None,
        _executemany: object,
    ) -> None:
        self._ended(connection, statement)

    def _failed(self, context: ExceptionContext) -> None:
        # Запрос, прерванный по statement_timeout, — самый медленный из всех.
        if context.connection is not None and context.statement is not None:
            self._ended(context.connection, context.statement)

    def _ended(self, connection: Connection, statement: str) -> None:
        started: float | None = connection.info.pop(self, None)
        if started is not None:
            self.record(statement, self._clock() - started)
