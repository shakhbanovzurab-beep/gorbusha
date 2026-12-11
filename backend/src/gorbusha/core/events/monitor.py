"""Outbox gauges read from the database: unpublished events and the oldest one's age (§16.4).

The backlog is a property of the database's database, not of a worker, so one process — the
scheduler — sets the gauges. Age matters more than count: a hundred fresh events are
work under load, one event an hour old means delivery is broken. the database is read on
its own; out of reach keeps its last values and is reported by its own metrics.
"""

from sqlalchemy import exc, func, select

from gorbusha.core.db.errors import DatabaseUnavailableError
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.metrics import EventMetrics
from gorbusha.core.events.records import OutboxMessage
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.observability.outage_log import OutageLog

# Возраст по часам сервера базы: часы процессов на это не влияют.
PENDING = select(
    func.count(),
    func.coalesce(func.extract("epoch", func.now() - func.min(OutboxMessage.occurred_at)), 0),
).where(OutboxMessage.published_at.is_(None))


class OutboxMonitor:
    """Refreshes the outbox gauges."""

    def __init__(self, transactions: Transactions, metrics: EventMetrics) -> None:
        self._transactions = transactions
        self._metrics = metrics
        self._outage = OutageLog("База не ответила замеру outbox")

    async def refresh(self) -> bool:
        """Read the outbox and set its gauges; False when the database did not answer."""
        try:
            async with self._transactions.begin(TenancyScope(), read_only=True) as session:
                count, age = (await session.execute(PENDING)).one()
        except DatabaseUnavailableError:
            # Отказ базы уже записан и посчитан Transactions.
            return False
        except exc.OperationalError as error:
            self._outage.failed(error)
            return False
        self._metrics.set_pending(int(count), max(float(age), 0.0))
        return True
