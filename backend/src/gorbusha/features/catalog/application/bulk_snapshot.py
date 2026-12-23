"""The prepared catalogue in the cache: versioned, gzipped, switched atomically.

A snapshot is one complete response body built from one repeatable-read state and
published with a single `SET`. A reader never sees a half-built catalogue: it either
gets the previous complete version or the next complete one. The database stays the
source of truth; every read compares a cheap fingerprint of it with the snapshot's,
and a mismatch rebuilds before anything is served.

The cache is an optimisation only. A miss, a corrupted value or a cache outage reads
PostgreSQL and publishes what it built; the response says where it came from in its
headers.

A build costs seconds of processor time and a hundred megabytes, and an import makes every
open cabinet ask for the catalogue at the same moment. So a process builds one snapshot of
a view at a time and everyone who asks meanwhile gets that one; between processes the lock
does the same. The process also keeps the last snapshots it served: a body of megabytes is
not read from the cache again for every request.
"""

import asyncio
import time
from collections import OrderedDict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Final, Protocol
from uuid import UUID

import structlog

from gorbusha.core.cache.port import Cache, CacheKey
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kv.locks import DistributedLocks, LockOutagePolicy
from gorbusha.core.runtime.single_flight import SingleFlight
from gorbusha.features.catalog.application.bulk_market_queries import (
    market_fingerprint,
    market_source,
)
from gorbusha.features.catalog.application.bulk_queries import (
    supplier_fingerprint,
    supplier_source,
)
from gorbusha.features.catalog.application.catalog_reads import CatalogPageFacts
from gorbusha.features.catalog.application.market_reads import MarketPageFacts
from gorbusha.features.catalog.application.snapshot_codec import (
    Snapshot,
    decode,
    encode,
    snapshot_of,
)
from gorbusha.features.catalog.infrastructure.snapshot_metrics import (
    SnapshotMetrics,
    SnapshotReadResult,
    SnapshotSource,
    SnapshotView,
)

# Версия растёт с содержимым тела: отпечаток видит данные, а не правила, по которым собран ответ.
CACHE_NAMESPACE: Final = "catalog.bulk.v3"
SNAPSHOT_TTL: Final = timedelta(hours=24)  # свежесть проверяет отпечаток (ADR 0097)
LOCK_TTL: Final = timedelta(seconds=30)
# Чужая сборка с повтором укладывается в это время; дольше читатель не ждёт и строит сам.
LOCK_WAIT: Final = timedelta(seconds=10)
LOCK_POLL: Final = timedelta(milliseconds=200)
REBUILD_ATTEMPTS: Final = 2
# Рынок и каталоги четырёх поставщиков с запасом; снимок занимает в памяти до пары мегабайт.
HELD_SNAPSHOTS: Final = 8
log = structlog.stdlib.get_logger(__name__)
__all__ = ["BulkSerializer", "CatalogSnapshots", "Snapshot"]


class BulkSerializer(Protocol):
    """Turns the read facts of one view into the exact bytes the endpoint serves."""

    def supplier(self, facts: CatalogPageFacts) -> bytes:
        """The supplier catalogue body."""
        ...

    def market(self, facts: MarketPageFacts) -> bytes:
        """The store market body."""
        ...


@dataclass(frozen=True, slots=True)
class _View:
    """One view: its cache key, the state of the database and how its body is built."""

    name: SnapshotView
    key: CacheKey
    current: Callable[[], Awaitable[str]]
    build: Callable[[], Awaitable[tuple[bytes, str, int]]]


@dataclass(frozen=True, slots=True)
class _Fresh:
    """A snapshot made ready for everyone who waited, and where it came from."""

    snapshot: Snapshot
    source: SnapshotSource
    result: SnapshotReadResult


class CatalogSnapshots:
    """Reads the prepared catalogue or rebuilds it from PostgreSQL."""

    def __init__(  # noqa: PLR0913, PLR0917 — the snapshot needs its five collaborators
        self,
        transactions: Transactions,
        cache: Cache,
        locks: DistributedLocks,
        serializer: BulkSerializer,
        metrics: SnapshotMetrics,
        ttl: timedelta = SNAPSHOT_TTL,
    ) -> None:
        self._transactions = transactions
        self._cache = cache
        self._locks = locks
        self._serializer = serializer
        self._metrics = metrics
        self._ttl = ttl
        self._builds: SingleFlight[_Fresh] = SingleFlight()
        self._held: OrderedDict[CacheKey, Snapshot] = OrderedDict()

    async def supplier(self, org_id: UUID) -> Snapshot:
        """The supplier's whole catalogue: cache when current, PostgreSQL otherwise."""

        async def build() -> tuple[bytes, str, int]:
            source = await supplier_source(self._transactions, org_id)
            body = await asyncio.to_thread(self._serializer.supplier, source.facts)
            return body, source.fingerprint, len(source.facts.items)

        async def current() -> str:
            return await supplier_fingerprint(self._transactions, org_id)

        return await self._load(_View("supplier", _key("supplier", org_id), current, build))

    async def market(self) -> Snapshot:
        """The whole store market: one snapshot per database."""

        async def build() -> tuple[bytes, str, int]:
            source = await market_source(self._transactions)
            body = await asyncio.to_thread(self._serializer.market, source.facts)
            return body, source.fingerprint, len(source.facts.items)

        async def current() -> str:
            return await market_fingerprint(self._transactions)

        return await self._load(_View("market", _key("market"), current, build))

    async def after_import(self, org_id: UUID) -> None:
        """Publish both views anew once the import has committed.

        The old snapshots stay until the new ones replace them: their fingerprint already
        says they are out of date, so nobody is served from them, and readers who come
        meanwhile wait for this build instead of starting their own. An import must not
        fail because the cache did: the failure is logged and counted, and the next read
        rebuilds from PostgreSQL.
        """
        try:
            await self.supplier(org_id)
            await self.market()
        except Exception as error:  # noqa: BLE001 — the import itself has already committed
            self._metrics.count_rebuild("supplier", "error")
            self._metrics.count_rebuild("market", "error")
            log.warning(
                "Снимок каталога не обновился после импорта",
                error=type(error).__name__,
            )

    async def _load(self, view: _View) -> Snapshot:
        """A snapshot of the current state: the held one, the published one or a new one."""
        fingerprint = await view.current()
        held = self._held.get(view.key)
        if held is not None and held.fingerprint == fingerprint:
            self._held.move_to_end(view.key)
            return self._serve(held, view.name, "cache", "hit")
        fresh = await self._builds.run(view.key.render(), lambda: self._refresh(view))
        return self._serve(fresh.snapshot, view.name, fresh.source, fresh.result)

    async def _refresh(self, view: _View) -> _Fresh:
        """What another process has published, or a build under the lock of the view."""
        published, result = await self._published(view)
        if published is not None:
            return published
        self._metrics.count_read(view.name, "cache", result)
        clock = asyncio.get_running_loop().time
        waited = clock() + LOCK_WAIT.total_seconds()
        while True:
            async with self._locks.hold(
                f"catalog.snapshot.{view.name}.{view.key.name}",
                ttl=LOCK_TTL,
                outage=LockOutagePolicy.FAIL_OPEN,
            ) as lease:
                if lease is not None or clock() >= waited:
                    # Пока ждали замок, другой процесс мог опубликовать свежий снимок.
                    published, _ = await self._published(view)
                    return published or await self._rebuild(view)
            await asyncio.sleep(LOCK_POLL.total_seconds())

    async def _published(self, view: _View) -> tuple[_Fresh | None, SnapshotReadResult]:
        """The cached snapshot when it describes the current state, and what was found."""
        cached = await self._cached(view.key, view.name)
        if cached is None:
            return None, "miss"
        if cached.fingerprint != await view.current():
            return None, "stale"
        self._keep(view.key, cached)
        return _Fresh(cached, "cache", "hit"), "hit"

    async def _rebuild(self, view: _View) -> _Fresh:
        """Build, publish and verify; a change during the build asks for one more pass."""
        snapshot: Snapshot | None = None
        for attempt in range(REBUILD_ATTEMPTS):
            started = time.perf_counter()
            body, fingerprint, items = await view.build()
            built_at = time.perf_counter()
            snapshot = await snapshot_of(view.name, fingerprint, items, body)
            await self._cache.set(view.key, encode(snapshot), self._ttl)
            self._keep(view.key, snapshot)
            self._metrics.count_rebuild(view.name, "ok")
            log.info(
                "Снимок каталога опубликован",
                view=view.name,
                version=snapshot.version,
                items=items,
                gzip_bytes=len(snapshot.gzipped),
                seconds=round(time.perf_counter() - started, 3),
                build_seconds=round(built_at - started, 3),
                gzip_seconds=round(time.perf_counter() - built_at, 3),
                attempt=attempt + 1,
            )
            if await view.current() == fingerprint:
                return _Fresh(snapshot, "database", "hit")
            log.info(
                "Каталог изменился во время сборки, повтор", view=view.name, attempt=attempt + 1
            )
        if snapshot is None:
            message = "снимок каталога не построен"
            raise RuntimeError(message)
        # Последний снимок целостен, но мог отстать на время сборки: следующий читатель
        # увидит несовпадение отпечатка и перестроит его. Неполную версию не отдаём.
        return _Fresh(snapshot, "database", "stale")

    def _keep(self, key: CacheKey, snapshot: Snapshot) -> None:
        self._held[key] = snapshot
        self._held.move_to_end(key)
        while len(self._held) > HELD_SNAPSHOTS:
            self._held.popitem(last=False)

    async def _cached(self, key: CacheKey, view: SnapshotView) -> Snapshot | None:
        value = await self._cache.get(key)
        if value is None:
            return None
        snapshot = decode(value, view)
        if snapshot is None:
            self._metrics.count_read(view, "cache", "error")
            log.warning("Снимок каталога в кэше повреждён", view=view)
            await self._cache.delete(key)
        return snapshot

    def _serve(
        self,
        snapshot: Snapshot,
        view: SnapshotView,
        source: SnapshotSource,
        result: SnapshotReadResult,
    ) -> Snapshot:
        age = max(0.0, (datetime.now(UTC) - snapshot.generated_at).total_seconds())
        served = replace(snapshot, age_seconds=age, source=source)
        self._metrics.count_read(view, source, result)
        self._metrics.observe(view, age, snapshot.items, len(snapshot.gzipped))
        return served


def _key(view: SnapshotView, org_id: UUID | None = None) -> CacheKey:
    parts: list[str] = [view]
    if org_id is not None:
        parts.append(str(org_id))
    return CacheKey(CACHE_NAMESPACE, ".".join(parts))
