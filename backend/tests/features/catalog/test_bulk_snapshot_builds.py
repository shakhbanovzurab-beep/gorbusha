"""The prepared catalogue under many readers, and the state its fingerprint sees."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from redis.asyncio import Redis
from sqlalchemy import func, select, update

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.bulk_market_queries import market_fingerprint
from gorbusha.features.catalog.application.bulk_queries import supplier_fingerprint
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.workspaces.infrastructure.organization_records import SupplierProfile
from tests.features.catalog.test_bulk_snapshot import add_list, seed, snapshots
from tests.harness.database_access import DatabaseAccess


async def test_many_readers_at_once_cost_one_build(
    db: DatabaseAccess, redis_cache: Redis, valkey: Redis
) -> None:
    await seed(db, 3)
    # Два сервиса — два процесса: замок и кэш у них общие, память — нет.
    processes = [snapshots(db, redis_cache, valkey) for _ in range(2)]

    served = await asyncio.gather(*(process.market() for process in processes for _ in range(20)))

    assert len({snapshot.version for snapshot in served}) == 1
    assert {snapshot.items for snapshot in served} == {3}


async def test_an_import_republishes_without_a_gap(
    db: DatabaseAccess, redis_cache: Redis, valkey: Redis
) -> None:
    org, vendor, _ = await seed(db, 3)
    worker, api = (snapshots(db, redis_cache, valkey) for _ in range(2))
    old = await api.market()
    await add_list(db, org, vendor, 2, offset=3)

    publishing = asyncio.create_task(worker.after_import(org))
    served = await asyncio.gather(*(api.market() for _ in range(10)))
    await publishing

    assert {snapshot.items for snapshot in served} == {5}
    assert len({snapshot.version for snapshot in served}) == 1
    assert served[0].version != old.version


async def test_a_change_that_commits_late_still_changes_the_state(db: DatabaseAccess) -> None:
    """A long import takes its moment first and commits last, after another supplier's edit."""
    late, _, _ = await seed(db, 2)
    early, _, _ = await seed(db, 2)
    scope = TenancyScope(org_id=early)
    async with db.transactions.begin(scope) as session:
        newest = datetime.now(UTC) + timedelta(minutes=5)
        await session.execute(update(MarketListing).values(updated_at=newest))
    market = await market_fingerprint(db.transactions)
    supplier = await supplier_fingerprint(db.transactions, late)

    async with db.transactions.begin(TenancyScope(org_id=late)) as session:
        moment = select(func.max(MarketListing.updated_at) - timedelta(milliseconds=1))
        first = select(MarketListing.id).order_by(MarketListing.id).limit(1)
        await session.execute(
            update(MarketListing)
            .where(MarketListing.id == first.scalar_subquery())
            .values(sale_price=Decimal(7), updated_at=moment.scalar_subquery())
        )

    assert await market_fingerprint(db.transactions) != market
    assert await supplier_fingerprint(db.transactions, late) != supplier


async def test_a_new_minimum_order_reaches_the_market(
    db: DatabaseAccess, redis_cache: Redis, valkey: Redis
) -> None:
    org, _, _ = await seed(db, 1)
    service = snapshots(db, redis_cache, valkey)
    before = await service.market()

    async with db.transactions.begin(TenancyScope(uuid.uuid4(), org)) as session:
        session.add(SupplierProfile(org_id=org, min_order=50_000))

    after = await service.market()
    assert after.source == "database"
    assert after.version != before.version
    assert b'"min_order":50000' in after.body()
