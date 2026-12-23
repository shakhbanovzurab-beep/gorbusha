"""Gauges of the Valkey servers: health, memory, durability and the replica's lag."""

import pytest
from prometheus_client import CollectorRegistry
from redis.asyncio import Redis

from gorbusha.core.kv.connection import connect_redis
from gorbusha.core.kv.monitor import ServerMonitor
from gorbusha.core.kv.server_metrics import ServerGauges, persistence_ok
from tests.core.kv.outages import closed_port, redis_url, silent_server

NOW = 1_800_000_000.0
PRIMARY = {
    "used_memory": 50,
    "maxmemory": 200,
    "connected_clients": 7,
    "rejected_connections": 1,
    "evicted_keys": 2,
    "uptime_in_seconds": 60,
    "aof_delayed_fsync": 3,
    "master_repl_offset": 1000,
    "slave_repl_offset": 5,
    "slave0": {"ip": "172.30.42.11", "state": "online", "offset": 990, "lag": 0},
    "slave1": {"ip": "172.30.42.12", "state": "wait_bgsave", "offset": 0, "lag": 0},
}


def value(registry: CollectorRegistry, name: str, server: str = "valkey") -> float | None:
    return registry.get_sample_value(f"gorbusha_valkey_{name}", {"server": server})


async def test_the_servers_are_measured_each_on_its_own(valkey: Redis, redis_cache: Redis) -> None:
    registry = CollectorRegistry()
    down = connect_redis(redis_url(closed_port()), "gorbusha-tests")
    servers = {"valkey": valkey, "down": down, "cache": redis_cache}
    monitor = ServerMonitor(servers, ServerGauges(registry))

    assert not await monitor.refresh()

    assert (value(registry, "up"), value(registry, "up", "cache")) == (1, 1)
    assert value(registry, "up", "down") == 0
    assert (value(registry, "memory_bytes") or 0) > 0
    assert value(registry, "persistence_ok") == 1
    await down.aclose()


async def test_a_silent_server_is_down_within_the_deadline() -> None:
    registry = CollectorRegistry()
    async with silent_server() as port:
        client = connect_redis(redis_url(port), "gorbusha-tests")
        assert not await ServerMonitor({"valkey": client}, ServerGauges(registry)).refresh()
        await client.aclose()

    assert value(registry, "up") == 0


def test_only_a_replica_that_receives_changes_counts() -> None:
    registry = CollectorRegistry()

    ServerGauges(registry).record("valkey", PRIMARY, NOW)

    assert value(registry, "replicas_online") == 1
    assert value(registry, "replica_lag_bytes") == 10
    assert value(registry, "memory_limit_bytes") == 200
    assert value(registry, "start_time_seconds") == NOW - 60
    assert value(registry, "delayed_fsyncs") == 3


@pytest.mark.parametrize(
    "field", ["aof_last_write_status", "aof_last_bgrewrite_status", "rdb_last_bgsave_status"]
)
def test_a_failed_write_to_disk_is_not_ok(field: str) -> None:
    assert persistence_ok({})
    assert not persistence_ok({field: "err"})
