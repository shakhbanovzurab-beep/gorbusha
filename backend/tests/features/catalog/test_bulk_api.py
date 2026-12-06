"""The bulk catalogue HTTP contract: gzip, ETag, headers and the documented shape."""

import uuid
from collections.abc import Sequence
from datetime import timedelta

import pytest
from prometheus_client import CollectorRegistry
from redis.asyncio import Redis

from gorbusha.core.cache.port import Cache, CacheKey
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kv.locks import DistributedLocks
from gorbusha.core.kv.metrics import KeyValueMetrics
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.bulk_snapshot import CatalogSnapshots
from gorbusha.features.catalog.channels.http import bulk as bulk_http
from gorbusha.features.catalog.channels.http.access import AccountAccess, AccountDependency
from gorbusha.features.catalog.channels.http.bulk import CatalogBulkOut, MarketBulkOut
from gorbusha.features.catalog.infrastructure.snapshot_metrics import SnapshotMetrics
from gorbusha.features.workspaces.contracts import AccountKind, Viewer
from tests.core.web.probe_app import build_probe_app, client_of
from tests.features.catalog.test_bulk_snapshot import add_list, seed
from tests.harness.database_access import DatabaseAccess


class MemoryCache(Cache):
    """A cache that stores exact bytes in the test process."""

    def __init__(self) -> None:
        self.values: dict[str, bytes] = {}

    async def get(self, key: CacheKey) -> bytes | None:
        return self.values.get(key.render())

    async def get_many(self, keys: Sequence[CacheKey]) -> list[bytes | None]:
        return [self.values.get(key.render()) for key in keys]

    async def set(self, key: CacheKey, value: bytes, ttl: timedelta) -> None:
        del ttl
        self.values[key.render()] = value

    async def delete(self, *keys: CacheKey) -> None:
        for key in keys:
            self.values.pop(key.render(), None)


def service(homes: DatabaseAccess, valkey: Redis) -> CatalogSnapshots:
    registry = CollectorRegistry()
    return CatalogSnapshots(
        homes.transactions,
        MemoryCache(),
        DistributedLocks(valkey, KeyValueMetrics(registry)),
        bulk_http.HttpBulkSerializer(),
        SnapshotMetrics(registry),
    )


def access(org: uuid.UUID, kind: AccountKind) -> AccountAccess:
    return AccountAccess(
        home=Home.RU,
        account_id=org,
        user_id=uuid.uuid4(),
        kind=kind,
        viewer=Viewer(user_id=uuid.uuid4(), account_id=org),
    )


def allows(account: AccountAccess) -> AccountDependency:
    async def dependency() -> AccountAccess:
        return account

    return dependency


def grant(monkeypatch: pytest.MonkeyPatch, name: str, account: AccountAccess) -> None:
    """Make a route's dependency answer with this account."""
    monkeypatch.setattr(bulk_http, name, lambda transactions, ports: allows(account))


async def test_the_bulk_catalogue_is_gzipped_etagged_and_complete(
    homes: DatabaseAccess, valkey: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    org, _, _ = await seed(homes, 5)
    snapshots = service(homes, valkey)
    grant(monkeypatch, "require_prices", access(org, AccountKind.SUPPLIER))
    grant(monkeypatch, "require_store", access(org, AccountKind.STORE))
    app = build_probe_app(
        extra=(bulk_http.build_bulk_router(snapshots, homes.transactions, PortDirectory()),)
    ).app

    async with client_of(app) as client:
        first = await client.get(
            "/api/v2/catalog/bulk",
            headers={"Accept-Encoding": "gzip"},
        )
        assert first.status_code == 200, first.text
        assert first.headers["content-encoding"] == "gzip"
        assert first.headers["x-catalog-snapshot-source"] == "database"
        assert first.headers["x-catalog-snapshot-items"] == "5"
        assert first.headers["vary"] == "Accept-Encoding"
        body = CatalogBulkOut.model_validate(first.json())
        assert len(body.items) == 5
        assert body.totals.products == 5

        cached = await client.get("/api/v2/catalog/bulk")
        assert cached.headers["x-catalog-snapshot-source"] == "cache"
        assert cached.headers["etag"] == first.headers["etag"]

        unchanged = await client.get(
            "/api/v2/catalog/bulk",
            headers={"If-None-Match": first.headers["etag"]},
        )
        assert unchanged.status_code == 304
        assert unchanged.content == b""


async def test_the_bulk_market_is_one_complete_body(
    homes: DatabaseAccess, valkey: Redis, monkeypatch: pytest.MonkeyPatch
) -> None:
    org, vendor, _ = await seed(homes, 3)
    await add_list(homes, org, vendor, 2, offset=3)
    snapshots = service(homes, valkey)
    grant(monkeypatch, "require_store", access(org, AccountKind.STORE))
    app = build_probe_app(
        extra=(bulk_http.build_bulk_router(snapshots, homes.transactions, PortDirectory()),)
    ).app

    async with client_of(app) as client:
        reply = await client.get("/api/v2/catalog/market/bulk")
        assert reply.status_code == 200, reply.text
        body = MarketBulkOut.model_validate(reply.json())
        assert len(body.items) == 5
        assert body.totals.products == 5
        empty = [item.name for item in body.items if not item.offers]
        assert not empty, empty
