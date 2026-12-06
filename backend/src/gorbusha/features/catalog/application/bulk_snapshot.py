"""The prepared catalogue in the cache: versioned, gzipped, switched atomically.

A snapshot is one complete response body built from one repeatable-read state and
published with a single `SET`. A reader never sees a half-built catalogue: it either
gets the previous complete version or the next complete one. The database stays the
source of truth; every read compares a cheap fingerprint of it with the snapshot's,
and a mismatch rebuilds before anything is served.

The cache is an optimisation only. A miss, a corrupted value or a cache outage reads
PostgreSQL and publishes what it built; the response says where it came from in its
headers.
"""

import gzip
import hashlib
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Final, Protocol
from uuid import UUID, uuid4

import structlog

from gorbusha.core.cache.port import Cache, CacheKey
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kv.locks import DistributedLocks, LockOutagePolicy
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
from gorbusha.features.catalog.infrastructure.snapshot_metrics import (
    SnapshotMetrics,
    SnapshotReadResult,
    SnapshotSource,
    SnapshotView,
)

MAGIC: Final = b"gorbusha-catalog-snapshot-1\n"
CACHE_NAMESPACE: Final = "catalog.bulk.v1"
SNAPSHOT_TTL: Final = timedelta(minutes=15)
LOCK_TTL: Final = timedelta(seconds=30)
REBUILD_ATTEMPTS: Final = 2
GZIP_LEVEL: Final = 5
log = structlog.stdlib.get_logger(__name__)


class BulkSerializer(Protocol):
    """Turns the read facts of one view into the exact bytes the endpoint serves."""

    def supplier(self, facts: CatalogPageFacts) -> bytes:
        """The supplier catalogue body."""
        ...

    def market(self, facts: MarketPageFacts) -> bytes:
        """The store market body."""
        ...


@dataclass(frozen=True, slots=True)
class Snapshot:
    """One complete response body and the state it describes."""

    view: SnapshotView
    version: str
    generated_at: datetime
    fingerprint: str
    items: int
    gzipped: bytes
    age_seconds: float
    source: str

    def body(self) -> bytes:
        """The JSON body, decompressed for a client that did not accept gzip."""
        return gzip.decompress(self.gzipped)


class CatalogSnapshots:
    """Reads the prepared catalogue or rebuilds it from PostgreSQL."""

    def __init__(  # noqa: PLR0913, PLR0917 — the snapshot needs its five collaborators
        self,
        transactions: HomeTransactions,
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

    async def supplier(self, home: Home, org_id: UUID) -> Snapshot:
        """The supplier's whole catalogue: cache when current, PostgreSQL otherwise."""
        key = _key("supplier", home, org_id)

        async def build() -> tuple[bytes, str, int]:
            source = await supplier_source(self._transactions, home, org_id)
            body = self._serializer.supplier(source.facts)
            return body, source.fingerprint, len(source.facts.items)

        async def current() -> str:
            return await supplier_fingerprint(self._transactions, home, org_id)

        return await self._load(key, "supplier", current, build)

    async def market(self, home: Home) -> Snapshot:
        """The whole store market: one snapshot per data home."""
        key = _key("market", home)

        async def build() -> tuple[bytes, str, int]:
            source = await market_source(self._transactions, home)
            body = self._serializer.market(source.facts)
            return body, source.fingerprint, len(source.facts.items)

        async def current() -> str:
            return await market_fingerprint(self._transactions, home)

        return await self._load(key, "market", current, build)

    async def after_import(self, home: Home, org_id: UUID) -> None:
        """Drop both views and rebuild them once the import has committed.

        An import must not fail because the cache did: the failure is logged and
        counted, the next read rebuilds from PostgreSQL and the fingerprint says
        whether the remaining snapshot is current.
        """
        try:
            await self._cache.delete(_key("supplier", home, org_id), _key("market", home))
            await self.supplier(home, org_id)
            await self.market(home)
        except Exception as error:  # noqa: BLE001 — the import itself has already committed
            self._metrics.count_rebuild("supplier", "error")
            self._metrics.count_rebuild("market", "error")
            log.warning(
                "Снимок каталога не обновился после импорта",
                home=home.value,
                error=type(error).__name__,
            )

    async def _load(
        self,
        key: CacheKey,
        view: SnapshotView,
        current: Callable[[], Awaitable[str]],
        build: Callable[[], Awaitable[tuple[bytes, str, int]]],
    ) -> Snapshot:
        """A current cached snapshot, or a complete one built and published now."""
        cached = await self._cached(key, view)
        fingerprint = await current()
        if cached is not None and cached.fingerprint == fingerprint:
            return self._serve(cached, view, "cache", "hit")
        if cached is None:
            self._metrics.count_read(view, "cache", "miss")
        else:
            self._metrics.count_read(view, "cache", "stale")
        lock_name = f"catalog.snapshot.{view}.{key.name}"
        async with self._locks.hold(lock_name, ttl=LOCK_TTL, outage=LockOutagePolicy.FAIL_OPEN):
            # Пока ждали замок, другой процесс мог опубликовать свежий снимок.
            cached = await self._cached(key, view)
            if cached is not None and cached.fingerprint == await current():
                return self._serve(cached, view, "cache", "hit")
            return await self._rebuild(key, view, current, build)

    async def _rebuild(
        self,
        key: CacheKey,
        view: SnapshotView,
        current: Callable[[], Awaitable[str]],
        build: Callable[[], Awaitable[tuple[bytes, str, int]]],
    ) -> Snapshot:
        """Build, publish and verify; a change during the build asks for one more pass."""
        snapshot: Snapshot | None = None
        for attempt in range(REBUILD_ATTEMPTS):
            started = time.perf_counter()
            body, fingerprint, items = await build()
            built_at = time.perf_counter()
            snapshot = _snapshot(view, fingerprint, items, body)
            await self._cache.set(key, _encode(snapshot), self._ttl)
            self._metrics.count_rebuild(view, "ok")
            log.info(
                "Снимок каталога опубликован",
                view=view,
                version=snapshot.version,
                items=items,
                gzip_bytes=len(snapshot.gzipped),
                seconds=round(time.perf_counter() - started, 3),
                build_seconds=round(built_at - started, 3),
                gzip_seconds=round(time.perf_counter() - built_at, 3),
                attempt=attempt + 1,
            )
            if await current() == fingerprint:
                return self._serve(snapshot, view, "database", "hit")
            log.info("Каталог изменился во время сборки, повтор", view=view, attempt=attempt + 1)
        if snapshot is None:
            message = "снимок каталога не построен"
            raise RuntimeError(message)
        # Последний снимок целостен, но мог отстать на время сборки: следующий читатель
        # увидит несовпадение отпечатка и перестроит его. Неполную версию не отдаём.
        return self._serve(snapshot, view, "database", "stale")

    async def _cached(self, key: CacheKey, view: SnapshotView) -> Snapshot | None:
        value = await self._cache.get(key)
        if value is None:
            return None
        snapshot = _decode(value, view)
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


def _key(view: SnapshotView, home: Home, org_id: UUID | None = None) -> CacheKey:
    parts = [view, home.value]
    if org_id is not None:
        parts.append(str(org_id))
    return CacheKey(CACHE_NAMESPACE, ".".join(parts))


def _snapshot(view: SnapshotView, fingerprint: str, items: int, body: bytes) -> Snapshot:
    now = datetime.now(UTC)
    version = f"{now:%Y%m%dT%H%M%S%f}-{uuid4().hex[:8]}"
    gzipped = gzip.compress(body, compresslevel=GZIP_LEVEL, mtime=0)
    return Snapshot(
        view=view,
        version=version,
        generated_at=now,
        fingerprint=fingerprint,
        items=items,
        gzipped=gzipped,
        age_seconds=0.0,
        source="database",
    )


def _encode(snapshot: Snapshot) -> bytes:
    meta = {
        "view": snapshot.view,
        "version": snapshot.version,
        "generated_at": snapshot.generated_at.isoformat(),
        "fingerprint": snapshot.fingerprint,
        "items": snapshot.items,
        "gzip_bytes": len(snapshot.gzipped),
        "sha256": hashlib.sha256(snapshot.gzipped).hexdigest(),
    }
    line = json.dumps(meta, separators=(",", ":"), ensure_ascii=False).encode()
    return MAGIC + line + b"\n" + snapshot.gzipped


def _decode(value: bytes, view: SnapshotView) -> Snapshot | None:
    if not value.startswith(MAGIC):
        return None
    line, separator, gzipped = value[len(MAGIC) :].partition(b"\n")
    if not separator:
        return None
    try:
        meta = json.loads(line)
        if meta.get("view") != view or not isinstance(meta.get("fingerprint"), str):
            return None
        if meta.get("sha256") != hashlib.sha256(gzipped).hexdigest():
            return None
        return Snapshot(
            view=view,
            version=str(meta["version"]),
            generated_at=datetime.fromisoformat(meta["generated_at"]),
            fingerprint=meta["fingerprint"],
            items=int(meta["items"]),
            gzipped=gzipped,
            age_seconds=0.0,
            source="cache",
        )
    except KeyError, TypeError, ValueError:
        return None
