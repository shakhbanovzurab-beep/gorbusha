"""A database that stops answering frees the request and the pool's connection by itself."""

import time
from datetime import timedelta

import pytest
import sqlalchemy as sa

from gorbusha.core.db.engines import DatabaseProfile
from gorbusha.core.db.errors import DatabaseUnavailableError
from gorbusha.core.kernel.tenancy import TenancyScope
from tests.core.db.tcp_proxy import CountingProxy, Upstream, through
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_url,
)
from tests.harness.run_slot import RunSlot

ONE_QUICK = DatabaseProfile(pool_size=1, statement_timeout=timedelta(milliseconds=100))
# Дедлайн 2,1 с, затем драйвер до 5 с отправляет отмену и до 5 с ждёт её исхода.
LONGEST_WAIT = 14.0


async def lose_the_path_midway(access: DatabaseAccess, proxy: CountingProxy) -> None:
    async with access.transactions.begin(TenancyScope(), read_only=True) as session:
        await session.execute(sa.text("SELECT 1"))
        proxy.silence()
        await session.execute(sa.text("SELECT 1"))


async def test_silence_midway_is_an_outage_and_the_pool_recovers(run_slot: RunSlot) -> None:
    target = run_slot.claimed.targets().application
    proxy = CountingProxy(Upstream(target.host, target.port))
    address = through(slot_url(run_slot), await proxy.start())
    try:
        async with open_database_access(address, ProcessShape(profile=ONE_QUICK)) as access:
            await access.gate.verify_at_start()
            started = time.monotonic()
            with pytest.raises(DatabaseUnavailableError):
                await lose_the_path_midway(access, proxy)
            assert time.monotonic() - started < LONGEST_WAIT

            proxy.resume()
            async with access.transactions.begin(TenancyScope(), read_only=True) as session:
                assert await session.scalar(sa.text("SELECT 1")) == 1
    finally:
        await proxy.stop()
