"""Short transactions of a tenancy scope (target architecture §7, §14 rule 1).

`begin(scope)` opens a session on the database and starts a transaction whose first
statement sets, for this transaction only, the statement timeout of the process role,
read-only mode, JIT compilation off (it cost short reads more than they took) and the
`app.user_id` and `app.org_id` that row-level security reads.
`SET LOCAL` dies with the transaction, so nothing reaches the next client of the same
server connection behind PgBouncer. The block commits on exit and rolls back on error.

There is no request-wide session: a handler commits before it answers and calls external
services between transactions, never inside one. Round trips per transaction: `BEGIN`,
the scope, one per statement, `COMMIT`: four for one read (§3).

The session remembers the scope and the mode of its transaction (`transaction_info`), so
work written into the caller's transaction — an outbox event — takes the transaction's
own tenancy instead of a second copy the caller could get wrong.
"""

import time
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass
from typing import Final

import structlog
from sqlalchemy import exc, text
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.database_checks import DatabaseGate
from gorbusha.core.db.database_roles import SWEEPER_ROLE
from gorbusha.core.db.engines import Databases
from gorbusha.core.db.errors import DatabaseUnavailableError, connection_failure
from gorbusha.core.db.interruptions import interruption
from gorbusha.core.db.metrics import DatabaseMetrics, UnavailableReason
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.observability.log_context import id_fields

# Один оператор — один обмен с сервером; пустая строка означает «нет» для app_*_id().
# JIT выключен: предикаты политики доступа завышают оценку стоимости коротких запросов, и
# PostgreSQL компилировал их дольше, чем выполнял (страница библиотеки встреч: 74 мс JIT из
# 106 мс на 5 000 встреч, 976 мс из 1 035 мс на 205 000).
SCOPE_SETTINGS: Final = (
    "SELECT set_config('statement_timeout', :statement_timeout, true), "
    "set_config('transaction_read_only', :read_only, true), "
    "set_config('jit', 'off', true), "
    "set_config('app.user_id', :user_id, true), "
    "set_config('app.org_id', :org_id, true)"
)
SCOPE_STATEMENT: Final = text(SCOPE_SETTINGS)
# Обход (ADR 0053 п. 2): та же команда переключает роль до конца транзакции — без лишнего обмена.
# Текст повторяет SCOPE_SETTINGS дословно: semgrep пропускает в text() только литерал; совпадение
# держит тест tests/core/db/test_transactions.py.
OPERATOR_SETTING: Final = text("SELECT set_config('app.operator', 'on', true)")
# Снимок каталога читает строки, правила и отпечаток одним состоянием: без этого между
# запросами одной транзакции мог бы пройти чужой импорт и опубликовать смесь двух версий.
REPEATABLE_STATEMENT: Final = text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
SWEEP_SCOPE_STATEMENT: Final = text(
    "SELECT set_config('statement_timeout', :statement_timeout, true), "
    "set_config('transaction_read_only', :read_only, true), "
    "set_config('jit', 'off', true), "
    "set_config('app.user_id', :user_id, true), "
    "set_config('app.org_id', :org_id, true), "
    "set_config('role', :role, true)"
)
TRANSACTION_INFO_KEY: Final = "gorbusha.transaction"
log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class TransactionInfo:
    """The tenancy scope and the mode of the transaction a session is in."""

    scope: TenancyScope
    read_only: bool


class SweepNotAllowedError(Exception):
    """A sweep transaction was asked for in a process role whose profile does not allow it."""


class NotAScopedTransactionError(Exception):
    """The session was not opened by `Transactions.begin`: its scope is unknown."""


class ReadOnlyScopeError(Exception):
    """A scope switch needs writes; this transaction is read-only."""


def transaction_info(session: AsyncSession) -> TransactionInfo:
    """The scope and mode of the session's transaction, as `Transactions.begin` opened it."""
    info = session.info.get(TRANSACTION_INFO_KEY)
    if not isinstance(info, TransactionInfo):
        message = "сессия открыта не через Transactions.begin: скоуп транзакции неизвестен"
        raise NotAScopedTransactionError(message)
    return info


class Transactions:
    """Opens transactions of a scope; slices receive it by injection."""

    def __init__(self, databases: Databases, gate: DatabaseGate, metrics: DatabaseMetrics) -> None:
        self._databases = databases
        self._gate = gate
        self._metrics = metrics
        timeout_ms = int(databases.profile.statement_timeout.total_seconds() * 1000)
        self._statement_timeout = str(timeout_ms)

    @asynccontextmanager
    async def begin(
        self,
        scope: TenancyScope,
        *,
        read_only: bool = False,
        sweep: bool = False,
        operator: bool = False,
        repeatable: bool = False,
    ) -> AsyncIterator[AsyncSession]:
        """A session in a transaction of the scope; commit on exit, rollback on error.

        `sweep` runs the transaction as the sweep role, which row-level security lets see
        every tenant's rows (ADR 0053 point 2); only the workers' and the scheduler's profiles
        allow it, and the agent's engineer command for reading only, so a request handler can
        never open one. `operator` marks an admin session for tables whose operator policy
        reads `app_operator()`; the route has already checked the admin cookie. `repeatable`
        reads every statement of the transaction from one snapshot; it costs nothing when the
        transaction runs one statement, so only multi-statement reads ask for it.
        """
        profile = self._databases.profile
        if sweep and not profile.sweeps:
            message = "обход по всем тенантам разрешён только воркерам и планировщику"
            raise SweepNotAllowedError(message)
        if sweep and profile.sweeps_read_only and not read_only:
            message = "обход этой роли — только на чтение"
            raise SweepNotAllowedError(message)
        await self._gate.ensure_open()
        factory = self._databases.sessions()
        started = time.perf_counter()
        async with self._interruptions(), factory() as session, session.begin():
            await self._acquire(session)
            if repeatable:
                # До первого запроса транзакции: после SCOPE_STATEMENT PostgreSQL уже откажет.
                await session.execute(REPEATABLE_STATEMENT)
            values = self._scope_values(scope, read_only=read_only)
            if sweep:
                await session.execute(SWEEP_SCOPE_STATEMENT, {**values, "role": SWEEPER_ROLE})
            else:
                await session.execute(SCOPE_STATEMENT, values)
            if operator:
                await session.execute(OPERATOR_SETTING)
            session.info[TRANSACTION_INFO_KEY] = TransactionInfo(scope, read_only=read_only)
            yield session
        log.debug(
            "Транзакция зафиксирована", read_only=read_only, sweep=sweep,
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
            **id_fields(user_id=scope.user_id, org_id=scope.org_id),
        )  # fmt: skip

    @asynccontextmanager
    async def use_scope(self, session: AsyncSession, scope: TenancyScope) -> AsyncIterator[None]:
        """Run statements of this transaction under another tenancy scope, on the same connection.

        Used when one transaction must change rows owned by two tenants and cannot open a
        nested transaction: the inner connection would wait for the outer one on a full pool,
        and the effect would commit separately from the caller. The previous scope is restored
        after flushing the inner writes.
        """
        info = transaction_info(session)
        if info.read_only:
            message = "переключение скоупа внутри транзакции требует записи"
            raise ReadOnlyScopeError(message)
        if info.scope == scope:
            yield
            return
        await session.execute(SCOPE_STATEMENT, self._scope_values(scope, read_only=False))
        session.info[TRANSACTION_INFO_KEY] = TransactionInfo(scope, read_only=False)
        try:
            yield
            await session.flush()
        except BaseException:
            # Python-ошибка оставляет транзакцию живой: возвращаем внешний скоуп до выхода.
            with suppress(exc.SQLAlchemyError):
                await session.execute(
                    SCOPE_STATEMENT, self._scope_values(info.scope, read_only=info.read_only)
                )
            session.info[TRANSACTION_INFO_KEY] = info
            raise
        await session.execute(
            SCOPE_STATEMENT, self._scope_values(info.scope, read_only=info.read_only)
        )
        session.info[TRANSACTION_INFO_KEY] = info

    @asynccontextmanager
    async def _interruptions(self) -> AsyncIterator[None]:
        """A transaction the database broke off is 503 and a retry, like a refused connection."""
        try:
            yield
        except exc.DBAPIError as error:
            reason = interruption(error)
            if reason is None:
                raise
            self._refuse(reason, error)
            raise DatabaseUnavailableError() from error

    async def _acquire(self, session: AsyncSession) -> None:
        """Take a pooled connection; a database out of reach becomes 503, not a stuck request."""
        try:
            # Соединение нужно только взять из пула; сам объект сессия хранит у себя.
            _connection = await session.connection()
        except exc.TimeoutError as error:
            self._refuse("pool_timeout", error)
            raise DatabaseUnavailableError() from error
        except exc.OperationalError as error:
            self._refuse("connect_failed", error)
            raise DatabaseUnavailableError() from error

    def _refuse(self, reason: UnavailableReason, error: exc.SQLAlchemyError) -> None:
        self._metrics.count_unavailable(reason)
        log.warning(
            "База не выполнила транзакцию",
            reason=reason,
            failure=connection_failure(error),
        )

    def _scope_values(self, scope: TenancyScope, *, read_only: bool) -> Mapping[str, str]:
        return {
            "statement_timeout": self._statement_timeout,
            "read_only": "on" if read_only else "off",
            "user_id": "" if scope.user_id is None else str(scope.user_id),
            "org_id": "" if scope.org_id is None else str(scope.org_id),
        }
