"""Reads `INFO` of the process's Valkey servers for the gauges and alerts (ADR 0126).

One process — the scheduler — asks each server every few seconds. A server that does not
answer is `up 0` and is asked again at the next turn; the others are still measured.
"""

import asyncio
import time
from collections.abc import Callable, Mapping
from datetime import timedelta
from typing import Final

from redis.asyncio import Redis

from gorbusha.core.kv.connection import REDIS_FAILURES, sentinels_of
from gorbusha.core.kv.server_metrics import ServerGauges
from gorbusha.core.observability.outage_log import OutageLog

INFO_DEADLINE: Final = timedelta(seconds=1)


class ServerMonitor:
    """Refreshes the gauges of every server it was given by name."""

    def __init__(
        self,
        servers: Mapping[str, Redis],
        gauges: ServerGauges,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._servers = servers
        self._gauges = gauges
        self._clock = clock
        self._outages = {
            name: OutageLog("Сервер Valkey не ответил замеру состояния") for name in servers
        }

    async def refresh(self) -> bool:
        """Measure every server; False when one did not answer in time."""
        answers = [await self._measure(name, client) for name, client in self._servers.items()]
        return all(answers)

    async def _measure(self, name: str, client: Redis) -> bool:
        try:
            async with asyncio.timeout(INFO_DEADLINE.total_seconds()):
                info = await client.info()
        except REDIS_FAILURES as error:
            self._gauges.silent(name)
            self._outages[name].failed(error, server=name)
            return False
        self._gauges.record(name, info, self._clock())
        await self._count_sentinels(name, client)
        return True

    async def _count_sentinels(self, name: str, client: Redis) -> None:
        sentinels = sentinels_of(client)
        if sentinels is not None:
            self._gauges.sentinels.labels(server=name).set(await sentinels.answering())
