"""Metrics of the database of one process (target architecture §16.5, §16.6).

Occupancy is read from the pool when Prometheus scrapes, so it costs nothing per request;
the ticket threshold is 70%. A transaction that got no connection — the pool wait ran out or
the database did not answer — or that the database broke off is counted by reason. The state
of the start check pages when the schema is behind the code.
"""

from collections.abc import Iterator
from typing import Literal

from prometheus_client import CollectorRegistry, Counter, Enum
from prometheus_client.core import GaugeMetricFamily, Metric
from prometheus_client.registry import Collector
from sqlalchemy.pool import QueuePool

from gorbusha.core.db.engines import Databases

type UnavailableReason = Literal[
    "pool_timeout",
    "connect_failed",
    "unverified",
    "connection_lost",
    "statement_timeout",
    "deadlock",
    "conflict",
]
type DatabaseStateName = Literal["unverified", "verified", "unreachable", "behind"]
DATABASE_STATES: tuple[DatabaseStateName, ...] = ("unverified", "verified", "unreachable", "behind")


class DatabaseMetrics:
    """Refused transactions and the check state of the database."""

    def __init__(self, registry: CollectorRegistry) -> None:
        self._unavailable = Counter(
            "gorbusha_db_unavailable",
            "Транзакции, которым база не дала соединения или которые она прервала",
            ("reason",),
            registry=registry,
        )
        self._state = Enum(
            "gorbusha_db_state",
            "Результат проверки базы: доступна ли и подходит ли схема коду",
            states=list(DATABASE_STATES),
            registry=registry,
        )
        self._state.state("unverified")

    def count_unavailable(self, reason: UnavailableReason) -> None:
        """Count one refused transaction."""
        self._unavailable.labels(reason=reason).inc()

    def record_state(self, state: DatabaseStateName) -> None:
        """Report the latest check result."""
        self._state.state(state)


class PoolOccupancy(Collector):
    """Connections in use and idle, and the pool size, at scrape time."""

    def __init__(self, databases: Databases) -> None:
        self._databases = databases

    def collect(self) -> Iterator[Metric]:
        """Read the pool once per scrape."""
        connections = GaugeMetricFamily(
            "gorbusha_db_pool_connections",
            "Соединения пула базы: занятые и свободные",
            labels=("state",),
        )
        capacity = GaugeMetricFamily("gorbusha_db_pool_capacity", "Размер пула базы в процессе")
        pool = self._databases.engine().pool
        if isinstance(pool, QueuePool):
            connections.add_metric(("in_use",), pool.checkedout())
            connections.add_metric(("idle",), pool.checkedin())
            capacity.add_metric((), pool.size())
        yield connections
        yield capacity


def register_pool_occupancy(registry: CollectorRegistry, databases: Databases) -> None:
    """Report the pool of the process's database in its registry."""
    registry.register(PoolOccupancy(databases))
