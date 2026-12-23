"""The database server's gauges: size, connections, locks, old transactions, broken indexes."""

import asyncio

from prometheus_client import CollectorRegistry
from sqlalchemy import text

from gorbusha.core.db.monitor import GAUGES, DatabaseMonitor
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from tests.core.kv.outages import closed_port
from tests.harness.database_access import DatabaseAccess, open_database_access
from tests.harness.run_slot import RunSlot

TAKE_LOCK = text("SELECT pg_advisory_xact_lock(726001)")
OBSERVE_FOR = 5.0


def value(registry: CollectorRegistry, name: str) -> float:
    sample = registry.get_sample_value(f"gorbusha_db_{name}")
    assert sample is not None
    return sample


async def test_every_gauge_is_read_from_the_server(db: DatabaseAccess) -> None:
    registry = CollectorRegistry()
    monitor = DatabaseMonitor(db.transactions, registry)

    assert await monitor.refresh()

    readings = {name: value(registry, name) for name in GAUGES}
    assert readings["size_bytes"] > 1_000_000
    assert 0 < readings["connections"] <= readings["connections_limit"]
    assert readings["xid_age"] > 0
    assert readings["invalid_indexes"] == 0


async def hold(transactions: Transactions, taken: asyncio.Event, release: asyncio.Event) -> None:
    async with transactions.begin(TenancyScope()) as session:
        await session.execute(TAKE_LOCK)
        taken.set()
        await release.wait()


async def test_a_session_that_waits_for_a_lock_is_seen_with_its_age(db: DatabaseAccess) -> None:
    registry = CollectorRegistry()
    monitor = DatabaseMonitor(db.transactions, registry)
    taken, release, second = asyncio.Event(), asyncio.Event(), asyncio.Event()
    holder = asyncio.create_task(hold(db.transactions, taken, release))
    await taken.wait()
    waiter = asyncio.create_task(hold(db.transactions, second, release))
    try:
        async with asyncio.timeout(OBSERVE_FOR):
            while True:
                await monitor.refresh()
                if (
                    value(registry, "lock_waiters") >= 1
                    and value(registry, "lock_wait_seconds") > 0
                ):
                    break
                await asyncio.sleep(0.05)
        waiters = value(registry, "lock_waiters")
        age = value(registry, "transaction_age_seconds")
    finally:
        release.set()
        await asyncio.gather(holder, waiter)

    assert waiters >= 1
    assert age > 0


async def test_an_unreachable_database_keeps_the_last_values(run_slot: RunSlot) -> None:
    url = run_slot.claimed.targets().application.url()
    port = url.get_secret_value().rpartition(":")[2].partition("/")[0]
    dead = type(url)(url.get_secret_value().replace(f":{port}/", f":{closed_port()}/"))
    async with open_database_access(dead) as access:
        assert not await DatabaseMonitor(access.transactions, access.registry).refresh()
