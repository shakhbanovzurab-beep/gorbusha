"""The Valkey client behind sentinels: it asks for the primary and follows a failover."""

import asyncio
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass

import pytest
import pytest_asyncio
from prometheus_client import CollectorRegistry
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import RedisError

from gorbusha.core.kv.connection import connect_redis
from gorbusha.core.kv.keys import build_key
from gorbusha.core.kv.monitor import ServerMonitor
from gorbusha.core.kv.primary import CHECK_EVERY_SECONDS
from gorbusha.core.kv.server_metrics import ServerGauges
from tests.core.db.tcp_proxy import CountingProxy
from tests.core.kv.fake_sentinel import FakeSentinel, sentinels_naming
from tests.core.kv.outages import closed_port, through, upstream_of

KEY = build_key("probe", "failover")
# Столько ждёт постановка задачи и взятие блокировки в запросе человека (§4.3).
CALL_DEADLINE_SECONDS = 0.05


@dataclass(frozen=True, slots=True)
class Pair:
    """Two ways to the slot's Valkey that play the primary and the replica promoted later."""

    client: Redis
    sentinels: list[FakeSentinel]
    primary: CountingProxy
    promoted_port: int

    def fail_over(self, *, told: int = 3) -> None:
        """The first `told` sentinels name the other server from now on, in a newer epoch."""
        for sentinel in self.sentinels[:told]:
            sentinel.primary_port = self.promoted_port
            sentinel.epoch += 1

    async def use(self, seconds: float) -> None:
        """Call the server all the time, as a process under load does."""
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            await self.client.ping()
            await asyncio.sleep(0.01)


@pytest_asyncio.fixture
async def pair(valkey: Redis) -> AsyncIterator[Pair]:
    primary, replica = CountingProxy(upstream_of(valkey)), CountingProxy(upstream_of(valkey))
    primary_port, promoted_port = await primary.start(), await replica.start()
    async with sentinels_naming(primary_port) as sentinels:
        # Порт адреса закрыт: соединение возможно только туда, куда укажут часовые.
        url = through(valkey, closed_port())
        client = connect_redis(url, "gorbusha-tests", sentinels=[one.url() for one in sentinels])
        yield Pair(client, sentinels, primary, promoted_port)
        await client.aclose()
    await primary.stop()
    await replica.stop()


async def test_connections_go_where_the_sentinels_point(pair: Pair) -> None:
    await pair.client.set(KEY, "1")

    assert await pair.client.get(KEY) == b"1"
    assert pair.primary.turns > 0


async def test_the_next_call_after_a_failover_reaches_the_new_primary(pair: Pair) -> None:
    await pair.client.set(KEY, "before")

    pair.fail_over()
    await pair.primary.cut()
    with pytest.raises((RedisError, OSError)):
        await pair.client.get(KEY)

    assert await pair.client.get(KEY) == b"before"


async def test_idle_connections_to_the_old_primary_are_dropped(pair: Pair) -> None:
    await asyncio.gather(*(pair.client.blpop([KEY], timeout=0.1) for _ in range(4)))
    pair.fail_over()

    # Пятое соединение открывается заново, узнаёт о новом основном и закрывает свободные.
    await asyncio.gather(*(pair.client.blpop([KEY], timeout=0.1) for _ in range(5)))
    pair.primary.reset()
    await asyncio.gather(*(pair.client.ping() for _ in range(5)))

    assert pair.primary.turns <= 4
    await asyncio.gather(*(pair.client.ping() for _ in range(5)))
    assert pair.primary.turns <= 4


async def test_a_primary_that_still_answers_is_left_once_replaced(pair: Pair) -> None:
    await pair.use(0.1)

    # О смене знает пока один часовой: у двоих прежний ответ с прежней эпохой.
    pair.fail_over(told=1)
    await pair.use(CHECK_EVERY_SECONDS * 2)
    pair.primary.reset()
    await pair.use(CHECK_EVERY_SECONDS * 2)

    assert pair.primary.turns == 0


async def test_a_busy_connection_to_the_old_primary_closes_after_its_call(pair: Pair) -> None:
    waiting = asyncio.ensure_future(pair.client.blpop([KEY], timeout=CHECK_EVERY_SECONDS * 3))
    await pair.use(0.1)
    pair.fail_over()
    await pair.use(CHECK_EVERY_SECONDS * 2)
    await waiting
    pair.primary.reset()

    await asyncio.gather(*(pair.client.ping() for _ in range(5)))

    assert pair.primary.turns == 0


async def test_sentinels_started_anew_are_believed(pair: Pair) -> None:
    pair.fail_over()
    await pair.client.ping()

    for sentinel in pair.sentinels:
        sentinel.epoch = 0
    await pair.client.connection_pool.disconnect()

    assert await pair.client.ping()


async def test_two_dead_sentinels_do_not_eat_the_deadline_of_a_call(pair: Pair) -> None:
    pair.sentinels[0].answers = False
    pair.sentinels[1].flags = "master,s_down"
    await pair.client.ping()
    await pair.client.connection_pool.disconnect()

    started = time.monotonic()
    async with asyncio.timeout(1):
        await pair.client.ping()

    assert time.monotonic() - started < CALL_DEADLINE_SECONDS * 4


async def test_the_monitor_counts_the_sentinels_that_answer(pair: Pair) -> None:
    pair.sentinels[0].answers = False
    registry = CollectorRegistry()

    assert await ServerMonitor({"valkey": pair.client}, ServerGauges(registry)).refresh()

    labels = {"server": "valkey"}
    assert registry.get_sample_value("gorbusha_valkey_sentinels_answering", labels) == 2


async def test_no_healthy_primary_is_a_connection_failure(pair: Pair) -> None:
    for sentinel in pair.sentinels:
        sentinel.flags = "master,o_down"

    with pytest.raises(RedisConnectionError):
        await pair.client.ping()

    for sentinel in pair.sentinels:
        sentinel.flags = "master"
    assert await pair.client.ping()
