"""State of the database server for gauges and alerts (§16.5, ADR 0126).

One process — the scheduler — reads PostgreSQL's own statistics views: they belong to the
server, not to a process, and the managed database exports no metrics of its own. The
application role sees every lock, table and connection count, but the start of a transaction
only for its own sessions: a long migration shows as the locks it holds others behind.
"""

from typing import Final

from prometheus_client import CollectorRegistry, Gauge
from sqlalchemy import text

from gorbusha.core.db.errors import DatabaseUnavailableError
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope

# Имя столбца ответа — имя метрики после gorbusha_db_.
GAUGES: Final = {
    "size_bytes": "Размер базы на диске сервера",
    "connections": "Открытые соединения сервера базы, со всеми его базами",
    "connections_limit": "Предел соединений сервера базы, max_connections",
    "lock_waiters": "Сеансы, которые ждут чужую блокировку",
    "lock_wait_seconds": "Сколько ждёт дольше всех ждущий блокировку сеанс",
    "transaction_age_seconds": "Возраст самой старой открытой транзакции приложения",
    "deadlocks": "Взаимные блокировки со сброса статистики базы",
    "temporary_bytes": "Записано во временные файлы со сброса статистики базы",
    "xid_age": "Возраст самого старого незамороженного номера транзакции",
    "invalid_indexes": "Индексы, построение которых прервалось: место занимают, чтению не служат",
    "dead_rows": "Удалённые строки таблиц, которые ещё не убрал автовакуум",
    "live_rows": "Живые строки таблиц по статистике",
}

SERVER_STATE = text(
    """
    SELECT
        pg_database_size(current_database()) AS size_bytes,
        (SELECT sum(numbackends) FROM pg_stat_database) AS connections,
        current_setting('max_connections')::int AS connections_limit,
        waits.waiters AS lock_waiters,
        waits.longest AS lock_wait_seconds,
        (SELECT COALESCE(max(EXTRACT(epoch FROM clock_timestamp() - xact_start)), 0)
            FROM pg_stat_activity
            WHERE datname = current_database() AND pid <> pg_backend_pid()
        ) AS transaction_age_seconds,
        own.deadlocks AS deadlocks,
        own.temp_bytes AS temporary_bytes,
        (SELECT age(datfrozenxid) FROM pg_database WHERE datname = current_database()) AS xid_age,
        (SELECT count(*) FROM pg_index WHERE NOT indisvalid) AS invalid_indexes,
        rows.dead AS dead_rows,
        rows.live AS live_rows
    FROM pg_stat_database own
    CROSS JOIN (
        SELECT
            count(*) AS waiters,
            COALESCE(max(EXTRACT(epoch FROM clock_timestamp() - waitstart)), 0) AS longest
        FROM pg_locks WHERE NOT granted
    ) waits
    CROSS JOIN (
        SELECT
            COALESCE(sum(n_dead_tup), 0) AS dead,
            COALESCE(sum(n_live_tup), 0) AS live
        FROM pg_stat_user_tables
    ) rows
    WHERE own.datname = current_database()
    """
)


class DatabaseMonitor:
    """Refreshes the gauges of the database server in one short read."""

    def __init__(self, transactions: Transactions, registry: CollectorRegistry) -> None:
        self._transactions = transactions
        self._gauges = {
            name: Gauge(f"gorbusha_db_{name}", description, registry=registry)
            for name, description in GAUGES.items()
        }

    async def refresh(self) -> bool:
        """Read the server's state; False when the database did not answer."""
        try:
            async with self._transactions.begin(TenancyScope(), read_only=True) as session:
                state = (await session.execute(SERVER_STATE)).mappings().one()
        except DatabaseUnavailableError:
            # Отказ базы уже записан и посчитан Transactions.
            return False
        for name, gauge in self._gauges.items():
            gauge.set(max(float(state[name]), 0.0))
        return True
