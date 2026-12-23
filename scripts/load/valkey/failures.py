"""Failures of Valkey on the stand: how long tasks are refused and what is lost.

Writers of the backend's own client append to a stream all the time, each call within the
50 ms a request may wait. A scenario breaks a server; the report says how long no write went
through, how many acknowledged writes are gone and whether a lock taken before survived.

    scripts/load/valkey/stand.sh test [scenario …]
"""

import asyncio
import itertools
import sys
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import SecretStr
from redis.asyncio import Redis
from redis.exceptions import RedisError

from gorbusha.core.kv.connection import REDIS_FAILURES, connect_redis
from gorbusha.core.kv.primary import PRIMARY_NAME

PROJECT = "gorbusha-valkey-stand"
NODES = {"172.30.43.10": "valkey", "172.30.43.11": "valkey-2"}
SENTINELS = ("valkey-sentinel-1", "valkey-sentinel-2", "valkey-sentinel-3")
STREAM, LOCK, BALLAST = "gorbusha:stand:tasks", "gorbusha:stand:lock", "gorbusha:stand:ballast"
CALL_SECONDS = 0.05
WRITERS = 4
RECOVERY_SECONDS = 40
# Реплике, которую нельзя потерять, — секунда журнала (appendfsync everysec).
MAY_LOSE_SECONDS = 1.0


async def docker(command: str, service: str, *rest: str) -> str:
    """One docker command on a container of the stand."""
    process = await asyncio.create_subprocess_exec(
        "docker", command, f"{PROJECT}-{service}-1", *rest,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
    )  # fmt: skip
    output, _ = await process.communicate()
    return output.decode()


@dataclass
class Writes:
    """Acknowledged writes with their time, and the refusals between them."""

    acknowledged: dict[bytes, float] = field(default_factory=dict)
    refused: int = 0
    kinds: set[str] = field(default_factory=set)

    def outage(self) -> float:
        """The longest time without a single acknowledged write."""
        times = sorted(self.acknowledged.values())
        return max((after - before for before, after in itertools.pairwise(times)), default=0.0)


@dataclass
class Stand:
    """The client of the backend, the sentinels and the writers' journal."""

    client: Redis
    sentinels: list[Redis]
    writes: Writes = field(default_factory=Writes)
    running: bool = True

    async def primary(self) -> str:
        """The container of the primary, as the sentinels name it."""
        for sentinel in self.sentinels:
            try:
                state = await sentinel.sentinel_master(PRIMARY_NAME)
            except REDIS_FAILURES:
                continue
            if isinstance(state, dict):
                return NODES[str(state["ip"])]
        message = "ни один часовой не ответил"
        raise RuntimeError(message)

    async def write(self) -> None:
        """Append one entry after another while the scenario runs."""
        while self.running:
            try:
                async with asyncio.timeout(CALL_SECONDS):
                    entry = await self.client.xadd(STREAM, {"task": "1"})
                self.writes.acknowledged[entry] = time.monotonic()
            except REDIS_FAILURES as error:
                self.writes.refused += 1
                self.writes.kinds.add(type(error).__name__)
            await asyncio.sleep(0.01)

    async def settled(self) -> None:
        """Wait until writes pass and the replica receives them."""
        async with asyncio.timeout(RECOVERY_SECONDS):
            while True:
                try:
                    info = await self.client.info("replication")
                    if info.get("connected_slaves") == 1 and info["slave0"]["state"] == "online":
                        return
                except (RedisError, OSError):
                    pass
                await asyncio.sleep(0.2)


type Scenario = Callable[[Stand], Awaitable[None]]


async def nothing(_stand: Stand) -> None:
    """No failure: what the check itself costs."""
    await asyncio.sleep(3)


async def replica_stops(stand: Stand) -> None:
    """The replica goes away and comes back; people must notice nothing."""
    primary = await stand.primary()
    [replica] = set(NODES.values()) - {primary}
    await docker("kill", replica)
    await asyncio.sleep(3)
    await docker("start", replica)


async def primary_restarts(stand: Stand) -> None:
    """A planned restart of the primary, shorter than the sentinels' patience."""
    await docker("restart", await stand.primary())


async def primary_killed(stand: Stand) -> None:
    """The primary dies at once and comes back after the replica took over."""
    primary = await stand.primary()
    await docker("kill", primary)
    await asyncio.sleep(12)
    await docker("start", primary)


async def primary_loses_its_disk(stand: Stand) -> None:
    """The primary comes back at once but empty: the replica must not copy the emptiness."""
    primary = await stand.primary()
    disk = "/node-1" if primary == "valkey" else "/node-2"
    await docker("kill", primary)
    await docker("exec", "disks", "sh", "-c", f"rm -rf {disk}/*")
    await docker("start", primary)
    await asyncio.sleep(12)


async def primary_freezes(stand: Stand) -> None:
    """The primary stops answering without closing connections, then wakes up demoted."""
    primary = await stand.primary()
    await docker("pause", primary)
    await asyncio.sleep(12)
    await docker("unpause", primary)


async def primary_stutters(stand: Stand) -> None:
    """The primary wakes up in the very second the replica takes over."""
    primary = await stand.primary()
    await docker("pause", primary)
    await asyncio.sleep(6)
    await docker("unpause", primary)
    await asyncio.sleep(6)


async def sentinel_and_primary_killed(stand: Stand) -> None:
    """The primary dies while one sentinel is down: two are still a majority."""
    primary = await stand.primary()
    await docker("kill", SENTINELS[0])
    await docker("kill", primary)
    await asyncio.sleep(12)
    await docker("start", primary)
    await docker("start", SENTINELS[0])


async def disk_fills(stand: Stand) -> None:
    """The primary's disk is full: writes are refused, none is lost, then space returns."""
    primary = await stand.primary()
    await docker("exec", primary, "sh", "-c", "dd if=/dev/zero of=/data/filler bs=1M 2>/dev/null")
    await asyncio.sleep(4)
    await docker("exec", primary, "rm", "/data/filler")


async def disk_stays_full(stand: Stand) -> None:
    """Nobody comes: the server answers the sentinels with an error too, and they replace it."""
    primary = await stand.primary()
    await docker("exec", primary, "sh", "-c", "dd if=/dev/zero of=/data/filler bs=1M 2>/dev/null")
    await asyncio.sleep(12)
    disk = "/node-1" if primary == "valkey" else "/node-2"
    await docker("exec", "disks", "rm", f"{disk}/filler")
    await docker("start", primary)
    if await stand.primary() == primary:
        message = "часовые не сменили основной с полным диском"
        raise RuntimeError(message)


async def full_disk_is_left(stand: Stand) -> None:
    """The runbook's answer to a full disk: change places while it is still full."""
    primary = await stand.primary()
    await docker("exec", primary, "sh", "-c", "dd if=/dev/zero of=/data/filler bs=1M 2>/dev/null")
    await asyncio.sleep(2)
    await change_places(stand)
    # Реплика, которой некуда писать, останавливается; в production её поднимает Docker.
    disk = "/node-1" if primary == "valkey" else "/node-2"
    await docker("exec", "disks", "rm", f"{disk}/filler")
    await docker("start", primary)
    if await stand.primary() == primary:
        message = "часовые не сменили основной с полным диском"
        raise RuntimeError(message)


async def change_places(_stand: Stand) -> None:
    """The planned switch of the runbook; people must notice at most a pause."""
    print(await docker("exec", SENTINELS[1], "sh", "/etc/gorbusha-valkey/failover.sh"), end="")
    await asyncio.sleep(2)


async def journal_breaks(stand: Stand) -> None:
    """A full disk leaves a hole in the journal; the node then restarts and must come back."""
    # Дыра остаётся в файле, который открыла полная копия или перезапись журнала, а не старт узла:
    # такой файл есть у бывшей реплики.
    await change_places(stand)
    await stand.settled()
    primary = await stand.primary()
    await disk_fills(stand)
    await asyncio.sleep(1)
    check = await docker(
        "exec", primary, "sh", "-c", "valkey-check-aof $(ls /data/appendonlydir/*.incr.aof)"
    )
    if "is not valid" not in check:
        message = f"журнал цел, сценарий ничего не проверил: {check}"
        raise RuntimeError(message)
    await docker("kill", primary)
    await docker("start", primary)
    await asyncio.sleep(12)


SCENARIOS: dict[str, Scenario] = {
    "no-failure": nothing,
    "replica-stops": replica_stops,
    "planned-switch": change_places,
    "primary-restarts": primary_restarts,
    "primary-killed": primary_killed,
    "primary-loses-its-disk": primary_loses_its_disk,
    "primary-freezes": primary_freezes,
    "primary-stutters": primary_stutters,
    "sentinel-and-primary-killed": sentinel_and_primary_killed,
    "disk-fills": disk_fills,
    "disk-stays-full": disk_stays_full,
    "full-disk-is-left": full_disk_is_left,
    "journal-breaks": journal_breaks,
}


async def play(stand: Stand, name: str) -> bool:
    """Run one scenario and print its line; whether only the allowed second was lost."""
    await stand.settled()
    await stand.client.delete(STREAM, LOCK)
    await stand.client.set(LOCK, "holder", nx=True, px=120_000)
    before = await stand.primary()
    stand.writes, stand.running = Writes(), True
    writers = [asyncio.create_task(stand.write()) for _ in range(WRITERS)]
    await asyncio.sleep(2)
    started = time.monotonic()
    await SCENARIOS[name](stand)
    await stand.settled()
    await asyncio.sleep(1)
    stand.running = False
    await asyncio.gather(*writers)
    writes = stand.writes
    kept = {entry for entry, _ in await stand.client.xrange(STREAM)}
    lost = [at for entry, at in writes.acknowledged.items() if entry not in kept]
    lost_span = max(lost) - min(lost) if lost else 0.0
    lock = await stand.client.get(LOCK)
    after = await stand.primary()
    good = lost_span <= MAY_LOSE_SECONDS and lock is not None
    print(
        f"{'ок  ' if good else 'СБОЙ'} {name:28} записей {len(writes.acknowledged):5}  "
        f"без записи {writes.outage():5.2f} с  отказов {writes.refused:4}  "
        f"потеряно {len(lost)} (за {lost_span:.2f} с)  блокировка {'цела' if lock else 'ПРОПАЛА'}  "
        f"основной {before} → {after}  всего {time.monotonic() - started:.0f} с  "
        f"{','.join(sorted(writes.kinds))}",
        flush=True,
    )
    return good


async def main(folder: Path, names: list[str]) -> int:
    """Play the named scenarios, all of them by default."""
    urls = (folder / "sentinel-urls").read_text().split(",")
    credentials = urlsplit(urls[0]).netloc.rpartition("@")[0]
    # Адрес сервера в ссылке не используется: основной называют часовые.
    client = connect_redis(
        SecretStr(f"redis://{credentials}@127.0.0.1:1/0"),
        "gorbusha-stand",
        sentinels=[SecretStr(url) for url in urls],
    )
    sentinels = [Redis.from_url(url, socket_timeout=1, socket_connect_timeout=1) for url in urls]
    stand = Stand(client, sentinels)
    results = [await play(stand, name) for name in names or SCENARIOS]
    for connection in (client, *sentinels):
        await connection.aclose()
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main(Path(sys.argv[1]), sys.argv[2:])))
