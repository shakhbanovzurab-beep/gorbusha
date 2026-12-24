"""The bulk catalogue snapshot: completeness, cache switch and refresh after import."""

import gzip
import json
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import cast

from prometheus_client import CollectorRegistry
from redis.asyncio import Redis

from gorbusha.core.cache.metrics import CacheMetrics
from gorbusha.core.cache.port import Cache, CacheKey
from gorbusha.core.cache.redis_cache import RedisCache
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.kv.locks import DistributedLocks
from gorbusha.core.kv.metrics import KeyValueMetrics
from gorbusha.core.pagination.page import PageRequest
from gorbusha.features.catalog.application.bulk_snapshot import CatalogSnapshots, Snapshot
from gorbusha.features.catalog.application.catalog_query import CatalogFilters
from gorbusha.features.catalog.application.catalog_reads import CatalogReads
from gorbusha.features.catalog.application.exports import CatalogExports
from gorbusha.features.catalog.application.importer import PriceListImporter
from gorbusha.features.catalog.application.job_recovery import CatalogJobRecovery
from gorbusha.features.catalog.application.market_query import MarketFilters
from gorbusha.features.catalog.application.market_reads import MarketReads
from gorbusha.features.catalog.application.recompute import RecomputeListings
from gorbusha.features.catalog.application.tasks import PARSE_PRICE_LIST, ParsePriceListPayload
from gorbusha.features.catalog.channels.http.bulk import HttpBulkSerializer
from gorbusha.features.catalog.channels.http.catalog_rows import page_out as catalog_page_out
from gorbusha.features.catalog.channels.http.market import page_out as market_page_out
from gorbusha.features.catalog.channels.tasks import task_handlers
from gorbusha.features.catalog.contracts.events import PriceChanged, PriceListUpdated
from gorbusha.features.catalog.domain.imports import ParsedRow, ParseResult
from gorbusha.features.catalog.infrastructure.records import PriceList, PriceListImport, Vendor
from gorbusha.features.catalog.infrastructure.snapshot_metrics import SnapshotMetrics
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.features.catalog.intake_bench import code_reader
from tests.harness.database_access import DatabaseAccess
from tests.support.unused_objects import UNUSED_OBJECTS


def parsed(index: int) -> ParsedRow:
    return ParsedRow(
        row=index,
        name=f"Телефон {index}",
        brand="Бренд",
        sku=f"SKU-{index}",
        price=Decimal(1000 + index),
        stock=index % 3,
        currency="RUB",
        storage=None,
        place=None,
    )


async def add_list(
    db: DatabaseAccess,
    org: uuid.UUID,
    vendor: uuid.UUID,
    amount: int,
    offset: int,
) -> uuid.UUID:
    """A price list with `amount` products; the import writes them into the catalogue."""
    price_id = uuid.uuid4()
    async with db.transactions.begin(TenancyScope(org_id=org)) as session:
        session.add(
            PriceList(
                id=price_id,
                org_id=org,
                vendor_id=vendor,
                kind="price",
                file_name=f"price-{price_id}.csv",
                file_key=str(price_id),
                file_size=10,
                status="processing",
                uploaded_at=datetime.now(UTC),
            )
        )
        session.add(
            PriceListImport(
                id=uuid.uuid4(), org_id=org, price_list_id=price_id, status="processing"
            )
        )
    importer = PriceListImporter(
        db.transactions,
        UNUSED_OBJECTS,
        EventOutbox(EventTypes([PriceListUpdated, PriceChanged])),
        code_reader(),
    )
    await importer._write(
        org,
        price_id,
        ParseResult(tuple(parsed(offset + index) for index in range(amount)), ()),
    )
    return price_id


async def seed(db: DatabaseAccess, amount: int) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    org, user, vendor = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    async with db.transactions.begin(TenancyScope(user, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"supplier-{org.hex[:8]}",
                name="Поставщик",
                kind="supplier",
                created_by=user,
            )
        )
        await session.flush()
        session.add(
            Membership(id=uuid.uuid4(), org_id=org, user_id=user, role="owner", job_title="head")
        )
        session.add(Vendor(id=vendor, org_id=org, name="Фирма", normalized_name="фирма"))
    price_id = await add_list(db, org, vendor, amount, offset=0)
    return org, vendor, price_id


def snapshots(db: DatabaseAccess, cache_client: Redis, valkey_client: Redis) -> CatalogSnapshots:
    registry = CollectorRegistry()
    return CatalogSnapshots(
        db.transactions,
        RedisCache(cache_client, CacheMetrics(registry)),
        DistributedLocks(valkey_client, KeyValueMetrics(registry)),
        HttpBulkSerializer(),
        SnapshotMetrics(registry),
        ttl=timedelta(minutes=5),
    )


def body(snapshot: Snapshot) -> dict[str, object]:
    return cast("dict[str, object]", json.loads(gzip.decompress(snapshot.gzipped)))


async def test_the_supplier_snapshot_is_complete_and_switches_atomically(
    db: DatabaseAccess, redis_cache: Redis, valkey: Redis
) -> None:
    org, vendor, _ = await seed(db, 3)
    service = snapshots(db, redis_cache, valkey)

    first = await service.supplier(org)
    first_body = body(first)
    assert first.source == "database"
    assert len(cast("list[object]", first_body["items"])) == 3
    assert cast("dict[str, object]", first_body["totals"])["products"] == 3

    cached = await service.supplier(org)
    assert (cached.source, cached.version) == ("cache", first.version)

    await add_list(db, org, vendor, 2, offset=3)
    await service.after_import(org)
    fresh = await service.supplier(org)
    assert fresh.version != first.version
    assert len(cast("list[object]", body(fresh)["items"])) == 5


async def test_the_market_snapshot_has_every_supplier_row(
    db: DatabaseAccess, redis_cache: Redis, valkey: Redis
) -> None:
    org, vendor, _ = await seed(db, 4)
    service = snapshots(db, redis_cache, valkey)

    first = await service.market()
    data = body(first)
    assert first.source == "database"
    assert len(cast("list[object]", data["items"])) == 4
    assert cast("dict[str, object]", data["totals"])["suppliers"] == 1

    cached = await service.market()
    assert (cached.source, cached.version) == ("cache", first.version)

    await add_list(db, org, vendor, 1, offset=9)
    changed = await service.market()
    assert changed.source == "database"
    assert changed.version != first.version
    assert len(cast("list[object]", body(changed)["items"])) == 5


class BrokenCache(Cache):
    """A cache that never answers and never stores: the read must still be complete."""

    async def get(self, key: CacheKey) -> bytes | None:
        del key
        return None

    async def get_many(self, keys: Sequence[CacheKey]) -> list[bytes | None]:
        return [None for _ in keys]

    async def set(self, key: CacheKey, value: bytes, ttl: timedelta) -> None:
        del key, value, ttl

    async def delete(self, *keys: CacheKey) -> None:
        del keys


async def test_a_cache_outage_reads_postgresql(db: DatabaseAccess, valkey: Redis) -> None:
    org, _, _ = await seed(db, 2)
    registry = CollectorRegistry()
    service = CatalogSnapshots(
        db.transactions,
        BrokenCache(),
        DistributedLocks(valkey, KeyValueMetrics(registry)),
        HttpBulkSerializer(),
        SnapshotMetrics(registry),
    )

    snapshot = await service.supplier(org)
    assert snapshot.source == "database"
    assert len(cast("list[object]", body(snapshot)["items"])) == 2


class ImportRecorder:
    """Stands in for the importer: remembers the committed run."""

    def __init__(self) -> None:
        self.runs: list[uuid.UUID] = []

    async def run(self, org_id: uuid.UUID, price_list_id: uuid.UUID, file_key: str) -> None:
        del price_list_id, file_key
        self.runs.append(org_id)


class RefreshRecorder:
    """Stands in for the snapshot service: remembers the post-import rebuild."""

    def __init__(self) -> None:
        self.refreshed: list[uuid.UUID] = []

    async def after_import(self, org_id: uuid.UUID) -> None:
        self.refreshed.append(org_id)


async def test_the_parse_task_refreshes_after_a_committed_import() -> None:
    org, price_id = uuid.uuid4(), uuid.uuid4()
    importer, refresh = ImportRecorder(), RefreshRecorder()
    handlers = task_handlers(
        cast("PriceListImporter", importer),
        cast("RecomputeListings", None),
        cast("CatalogExports", None),
        cast("CatalogSnapshots", refresh),
        cast("CatalogJobRecovery", None),
    )
    parse = next(handler for handler in handlers if handler.task == PARSE_PRICE_LIST)
    await parse.handle(ParsePriceListPayload(org_id=org, price_list_id=price_id, file_key="key"))
    assert importer.runs == [org]
    assert refresh.refreshed == [org]


async def test_the_bulk_bodies_match_the_page_endpoints(
    db: DatabaseAccess, redis_cache: Redis, valkey: Redis
) -> None:
    org, vendor, _ = await seed(db, 5)
    await add_list(db, org, vendor, 2, offset=5)
    service = snapshots(db, redis_cache, valkey)
    await service.after_import(org)

    supplier = body(await service.supplier(org))
    page = catalog_page_out(
        await CatalogReads(db.transactions).products(org, CatalogFilters(), PageRequest(100))
    ).model_dump(mode="json")
    items = cast("list[dict[str, object]]", supplier["items"])
    offers = [cast("list[object]", item.pop("offers")) for item in items]
    assert items == page["items"]
    assert [found[0] for found in offers] == [item["best_offer"] for item in items]
    assert supplier["totals"] == page["totals"]
    assert supplier["facets"] == page["facets"]

    market = body(await service.market())
    market_page = market_page_out(
        await MarketReads(db.transactions).rows(MarketFilters(), PageRequest(100))
    ).model_dump(mode="json")
    assert market["items"] == market_page["items"]
    assert market["totals"] == market_page["totals"]
    assert market["facets"] == market_page["facets"]
