"""The seeded trade and the platform over it, for the evaluation's own tests."""

from collections.abc import AsyncIterator

import pytest_asyncio
from redis.asyncio import Redis

from tests.evals.leo.bench import LeoBench
from tests.evals.leo.live import trading
from tests.evals.leo.seeding import Seeded
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot
from tests.harness.settings import HarnessSettings


@pytest_asyncio.fixture
async def world(
    db: DatabaseAccess, valkey: Redis, run_slot: RunSlot, harness_settings: HarnessSettings
) -> AsyncIterator[tuple[LeoBench, Seeded]]:
    """The seeded trade and the platform over it; the slot is emptied by its fixtures."""
    del db, valkey
    async with trading(run_slot, harness_settings) as opened:
        yield opened
