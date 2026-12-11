"""Metrics of the outbox and of event deliveries (target architecture §16.4, §16.7).

Labels come from closed sets: the database, the reason a row was held back, the table and
the consumer — a name some slice declared. The pending gauges are properties of the database's
database, set by one process (the scheduler), not by every worker. The monitor "outbox
events older than 5 min" (§16.4) pages on `gorbusha_outbox_oldest_age_seconds`.
"""

from typing import Literal

from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram

type HoldBackReason = Literal["queue_unavailable", "unknown_event_type", "unregistered_delivery"]
type PurgedTable = Literal["outbox_messages", "processed_events"]
# Тик идёт до 15 с проходами по 100 строк: десятки проходов и тысячи строк — норма пика.
TICK_PASS_BUCKETS = (0, 1, 2, 4, 8, 16, 32, 64, 128, float("inf"))
TICK_ROW_BUCKETS = (0, 1, 10, 100, 1_000, 10_000, float("inf"))


class EventMetrics:
    """Counters of the relay, the purge and the deliveries, and the outbox gauges."""

    def __init__(self, registry: CollectorRegistry) -> None:
        self._published = Counter(
            "gorbusha_outbox_published",
            "События outbox, доставки которых поставлены в очереди",
            registry=registry,
        )
        self._held_back = Counter(
            "gorbusha_outbox_held_back",
            "События outbox, отложенные relay с паузой: доставки не поставлены",
            ("reason",),
            registry=registry,
        )
        self._purged = Counter(
            "gorbusha_outbox_purged_rows",
            "Строки outbox и отметок доставки, удалённые по сроку хранения",
            ("table",),
            registry=registry,
        )
        self._duplicates = Counter(
            "gorbusha_event_duplicate_deliveries",
            "Повторные доставки событий, пропущенные по отметке потребителя",
            ("consumer",),
            registry=registry,
        )
        self._tick_passes = Histogram(
            "gorbusha_outbox_relay_tick_passes",
            "Проходы relay за один тик",
            buckets=TICK_PASS_BUCKETS,
            registry=registry,
        )
        self._tick_rows = Histogram(
            "gorbusha_outbox_relay_tick_rows",
            "Строки outbox, взятые relay за один тик",
            buckets=TICK_ROW_BUCKETS,
            registry=registry,
        )
        self._budget_exhausted = Counter(
            "gorbusha_outbox_relay_budget_exhausted",
            "Тики relay, прерванные бюджетом при готовых событиях: нагрузка выше пропускной",
            registry=registry,
        )
        self.pending = Gauge(
            "gorbusha_outbox_pending",
            "Неопубликованные события outbox",
            registry=registry,
        )
        self.oldest_age = Gauge(
            "gorbusha_outbox_oldest_age_seconds",
            "Возраст самого старого неопубликованного события outbox",
            registry=registry,
        )

    def count_published(self, count: int) -> None:
        """Events whose deliveries the relay queued."""
        self._published.inc(count)

    def observe_tick(self, passes: int, rows: int) -> None:
        """The passes and the rows of one relay tick."""
        self._tick_passes.observe(passes)
        self._tick_rows.observe(rows)

    def count_budget_exhausted(self) -> None:
        """A tick the drain budget cut while full batches were still coming."""
        self._budget_exhausted.inc()

    def count_held_back(self, reason: HoldBackReason) -> None:
        """One event the relay could not pass on and will retry after a pause."""
        self._held_back.labels(reason=reason).inc()

    def count_purged(self, table: PurgedTable, count: int) -> None:
        """Rows removed after their retention."""
        self._purged.labels(table=table).inc(count)

    def count_duplicate(self, consumer: str) -> None:
        """One delivery of an event the consumer had already applied."""
        self._duplicates.labels(consumer=consumer).inc()

    def set_pending(self, count: int, oldest_age_seconds: float) -> None:
        """The unpublished events of the database and the age of the oldest one."""
        self.pending.set(count)
        self.oldest_age.set(oldest_age_seconds)
