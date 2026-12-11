"""The readiness probe of the database: its own pool, and `down` for a closed database."""

import pytest

from gorbusha.core.db.database_checks import DatabaseMisconfiguredError
from gorbusha.core.db.migrations import MigrationHistory
from gorbusha.core.health.dependencies import database_probe
from gorbusha.core.health.probes import probe_dependencies
from tests.core.db.tcp_proxy import CountingProxy, through
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_url,
)
from tests.harness.run_slot import RunSlot

FUTURE_REVISION = "f1f1f1f1f1f1"


async def test_the_database_answers(database_access: DatabaseAccess) -> None:
    probes = [database_probe(database_access.databases, database_access.gate)]

    assert await probe_dependencies(probes) == {"database": "ok"}


async def test_a_database_out_of_reach_is_down(run_slot: RunSlot) -> None:
    proxy = CountingProxy(None)
    url = through(slot_url(run_slot), await proxy.start())
    try:
        async with open_database_access(url) as access:
            statuses = await probe_dependencies([database_probe(access.databases, access.gate)])
    finally:
        await proxy.stop()

    assert statuses == {"database": "down"}


async def test_a_database_the_check_closed_is_down_although_it_answers(run_slot: RunSlot) -> None:
    applied = MigrationHistory.load()
    ahead = MigrationHistory(head=FUTURE_REVISION, revisions=applied.revisions | {FUTURE_REVISION})

    async with open_database_access(slot_url(run_slot), ProcessShape(history=ahead)) as access:
        with pytest.raises(DatabaseMisconfiguredError):
            await access.gate.verify_at_start()
        statuses = await probe_dependencies([database_probe(access.databases, access.gate)])

    assert statuses == {"database": "down"}
