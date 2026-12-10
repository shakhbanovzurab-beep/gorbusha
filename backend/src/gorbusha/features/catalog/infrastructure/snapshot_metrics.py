"""Prometheus signals of the prepared catalogue snapshots.

The view is a closed label: `supplier` or `market`. The account, the version and the
key never become labels; they would multiply the series without a dashboard behind them.
"""

from typing import Literal

from prometheus_client import CollectorRegistry, Counter, Gauge

type SnapshotView = Literal["supplier", "market"]
type SnapshotSource = Literal["cache", "database"]
type SnapshotReadResult = Literal["hit", "miss", "stale", "error"]


class SnapshotMetrics:
    """Reads, rebuilds and the age of what the cache currently holds."""

    def __init__(self, registry: CollectorRegistry) -> None:
        self._reads = Counter(
            "gorbusha_catalog_snapshot_reads",
            "Чтения подготовленного каталога: откуда и чем закончились",
            ("view", "source", "result"),
            registry=registry,
        )
        self._rebuilds = Counter(
            "gorbusha_catalog_snapshot_rebuilds",
            "Перестройки подготовленного каталога",
            ("view", "result"),
            registry=registry,
        )
        self._age = Gauge(
            "gorbusha_catalog_snapshot_age_seconds",
            "Возраст подготовленного каталога, который увидел последний читатель",
            ("view",),
            registry=registry,
        )
        self._items = Gauge(
            "gorbusha_catalog_snapshot_items",
            "Строк в подготовленном каталоге",
            ("view",),
            registry=registry,
        )
        self._bytes = Gauge(
            "gorbusha_catalog_snapshot_gzip_bytes",
            "Размер сжатого снимка каталога в байтах",
            ("view",),
            registry=registry,
        )

    def count_read(
        self, view: SnapshotView, source: SnapshotSource, result: SnapshotReadResult
    ) -> None:
        """One read and where its rows came from."""
        self._reads.labels(view=view, source=source, result=result).inc()

    def count_rebuild(self, view: SnapshotView, result: Literal["ok", "error"]) -> None:
        """One rebuild of a view."""
        self._rebuilds.labels(view=view, result=result).inc()

    def observe(self, view: SnapshotView, age_seconds: float, items: int, gzip_bytes: int) -> None:
        """The age and size of the snapshot the reader got."""
        self._age.labels(view=view).set(age_seconds)
        self._items.labels(view=view).set(items)
        self._bytes.labels(view=view).set(gzip_bytes)
