"""The seeded trade and the platform over it, for the evaluation's own tests."""

from collections.abc import AsyncIterator
from typing import Final

import pytest_asyncio
from redis.asyncio import Redis

from tests.evals.leo.bench import LeoBench
from tests.evals.leo.live import trading
from tests.evals.leo.seeding import Seeded
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot
from tests.harness.settings import HarnessSettings

# Маршрут роли должен существовать, а провайдера у тестов нет: модель всегда подменена.
NO_PROVIDER: Final = {
    "OPENROUTER_API_KEY": "not-a-key",
    "AGENT_STANDARD_MODEL": "scripted/model",
}


@pytest_asyncio.fixture
async def world(
    db: DatabaseAccess, valkey: Redis, run_slot: RunSlot, harness_settings: HarnessSettings
) -> AsyncIterator[tuple[LeoBench, Seeded]]:
    """The seeded trade and the platform over it; the slot is emptied by its fixtures."""
    del db, valkey
    async with trading(run_slot, harness_settings, NO_PROVIDER) as opened:
        yield opened
