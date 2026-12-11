"""The partition upkeep of the database: each registered table keeps its window of months (§8.2).

One tick and day runs `maintain_monthly_partitions` for every table in
`partition_policies`, each in its own transaction, so one table's lock or failure never
holds back the others. It creates the partitions due ahead, drops the expired ones and
reports how far ahead the table can take rows: `gorbusha_partition_coverage_seconds` below
a month pages long before an insert could find no partition (§16.4).
"""

from dataclasses import dataclass
from datetime import datetime

import structlog
from prometheus_client import CollectorRegistry, Counter, Gauge
from sqlalchemy import func, select

from gorbusha.core.db.partitions.policy import maintain
from gorbusha.core.db.partitions.records import PartitionPolicy
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope

log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class TableUpkeep:
    """What one table's upkeep did and how far ahead it is covered."""

    table: str
    created: tuple[str, ...]
    dropped: tuple[str, ...]
    deferred: tuple[str, ...]
    covered_until: datetime | None


class PartitionMetrics:
    """Partitions created and dropped, and the coverage ahead, by table."""

    def __init__(self, registry: CollectorRegistry) -> None:
        labels = ("table",)
        self._created = Counter(
            "gorbusha_partitions_created",
            "Созданные помесячные партиции",
            labels,
            registry=registry,
        )
        self._dropped = Counter(
            "gorbusha_partitions_dropped",
            "Помесячные партиции, удалённые по сроку хранения",
            labels,
            registry=registry,
        )
        self._coverage = Gauge(
            "gorbusha_partition_coverage_seconds",
            "Сколько секунд вперёд таблица принимает строки: до конца последней партиции",
            labels,
            registry=registry,
        )

    def record(self, upkeep: TableUpkeep, coverage_seconds: float) -> None:
        """One table's upkeep in the database."""
        labels = {"table": upkeep.table}
        self._created.labels(**labels).inc(len(upkeep.created))
        self._dropped.labels(**labels).inc(len(upkeep.dropped))
        self._coverage.labels(**labels).set(coverage_seconds)


class PartitionUpkeep:
    """Keeps the partitions of every registered table of the database."""

    def __init__(self, transactions: Transactions, metrics: PartitionMetrics) -> None:
        self._transactions = transactions
        self._metrics = metrics

    async def maintain(self) -> list[TableUpkeep]:
        """Run the upkeep of each registered table of the database, one transaction each."""
        scope = TenancyScope()
        async with self._transactions.begin(scope, read_only=True) as session:
            tables = (await session.scalars(select(PartitionPolicy.table_name))).all()
        results = []
        for table in sorted(tables):
            async with self._transactions.begin(scope) as session:
                row = (await session.execute(maintain(table))).one()
                now = (await session.execute(select(func.now()))).scalar_one()
            upkeep = TableUpkeep(
                table=table,
                created=tuple(row.created),
                dropped=tuple(row.dropped),
                deferred=tuple(row.deferred),
                covered_until=row.covered_until,
            )
            covered = upkeep.covered_until
            self._metrics.record(upkeep, (covered - now).total_seconds() if covered else 0)
            if upkeep.created or upkeep.dropped or upkeep.deferred:
                log.info(
                    "Помесячные партиции обновлены",
                    table=table,
                    created=list(upkeep.created),
                    dropped=list(upkeep.dropped),
                    deferred=list(upkeep.deferred),
                )
            results.append(upkeep)
        return results
