"""Failure runs against the load stand: PostgreSQL, PgBouncer and both Valkey break one at a time.

This process stands between the API and its services as TCP proxies, so nothing shared is ever
stopped. A fault is one of:

- `refuse` — connections are closed at once, as after a crash or a restart of the service;
- `hang` — connections stay open and nothing passes, as in a network partition;
- `slow` — every answer of the service comes 300 ms later.

For each fault the usual mix of both cabinets works before it, during it and after it. The table
shows what people got in each phase, how long they waited, and how soon every service of the API was
well again.

    LOAD_PGBOUNCER_PORT=26433 LOAD_VALKEY_PORT=26379 LOAD_REDIS_CACHE_PORT=26380 \\
        scripts/load/stand.sh api          # terminal 2, once this script has printed "ready"
    uv run python ../scripts/load/failures.py --people 10 --seconds 10   # terminal 1, backend/

PostgreSQL behind PgBouncer is the fault of a failed-over cluster: there the API must go through the
stand's own pooler (`scripts/load/stand.sh pooler`, LOAD_PGBOUNCER_PORT=26432), and the run names it
with `--services postgres`.

The ports of the real services are read from LOCAL_PGBOUNCER_PORT, LOCAL_VALKEY_PORT,
LOCAL_REDIS_CACHE_PORT and LOCAL_POSTGRES_PORT, with the defaults of `compose.dev.yaml`. The
addresses are loopback only.
"""

import argparse
import asyncio
import contextlib
import os
import time
from dataclasses import dataclass, field

import aiohttp
from commerce_load import Step, percentile, reads, trade

HTTP = f"http://127.0.0.1:{os.environ.get('LOAD_HTTP_PORT', '18080')}"
OPS = f"http://127.0.0.1:{os.environ.get('LOAD_OPS_PORT', '19180')}"
SLOW_SECONDS = 0.3
CHUNK = 64 * 1024


@dataclass
class Proxy:
    """One service behind a TCP proxy whose behaviour changes while it works."""

    name: str
    listen: int
    target: int
    mode: str = "ok"
    writers: set[asyncio.StreamWriter] = field(default_factory=set)
    passing: asyncio.Event = field(default_factory=asyncio.Event)

    async def start(self) -> asyncio.Server:
        self.passing.set()
        return await asyncio.start_server(self._serve, "127.0.0.1", self.listen)

    def become(self, mode: str) -> None:
        """Switch the behaviour; a crash also breaks the connections that are already open."""
        self.mode = mode
        if mode == "hang":
            self.passing.clear()
        else:
            self.passing.set()
        if mode == "refuse":
            for writer in list(self.writers):
                writer.transport.abort()

    async def _serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if self.mode == "refuse":
            writer.transport.abort()
            return
        try:
            upstream_reader, upstream = await asyncio.open_connection("127.0.0.1", self.target)
        except OSError:
            writer.transport.abort()
            return
        self.writers |= {writer, upstream}
        try:
            await asyncio.gather(
                self._pump(reader, upstream, answers=False),
                self._pump(upstream_reader, writer, answers=True),
            )
        finally:
            self.writers -= {writer, upstream}

    async def _pump(
        self, source: asyncio.StreamReader, sink: asyncio.StreamWriter, *, answers: bool
    ) -> None:
        with contextlib.suppress(OSError):
            while data := await source.read(CHUNK):
                await self.passing.wait()
                if answers and self.mode == "slow":
                    await asyncio.sleep(SLOW_SECONDS)
                sink.write(data)
                await sink.drain()
        sink.close()


def port(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


def proxies() -> list[Proxy]:
    return [
        Proxy(
            "database",
            port("LOAD_PROXY_PORT", 26433),
            port("LOCAL_PGBOUNCER_PORT", 16433),
        ),
        Proxy("valkey", port("LOAD_VALKEY_PORT", 26379), port("LOCAL_VALKEY_PORT", 16379)),
        Proxy(
            "cache",
            port("LOAD_REDIS_CACHE_PORT", 26380),
            port("LOCAL_REDIS_CACHE_PORT", 16380),
        ),
        Proxy("postgres", port("LOAD_POSTGRES_PORT", 25433), port("LOCAL_POSTGRES_PORT", 15433)),
    ]


async def work(people: int, seconds: float) -> Step:
    """The mix of both cabinets with one trade in ten, for this long."""
    step = Step()
    deadline = time.monotonic() + seconds
    async with aiohttp.ClientSession(
        connector=aiohttp.TCPConnector(limit=0), timeout=aiohttp.ClientTimeout(total=30)
    ) as http:

        async def person(number: int) -> None:
            while time.monotonic() < deadline:
                await (trade if number % 10 == 0 else reads)(http, step)

        await asyncio.gather(*(person(number) for number in range(people)))
    return step


async def probe(name: str) -> tuple[str, dict[str, str]]:
    """What one operations probe says: its status and the state of every service of the API."""
    try:
        async with (
            aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as http,
            http.get(f"{OPS}/{name}") as response,
        ):
            return str(response.status), (await response.json()).get("dependencies", {})
    except (aiohttp.ClientError, TimeoutError) as error:
        return type(error).__name__, {}


async def until_well(limit: float = 60) -> float | None:
    """Seconds until the API reports every service as well, or None when it did not in time."""
    started = time.monotonic()
    while time.monotonic() - started < limit:
        status, services = await probe("readyz")
        if status == "200" and all(state == "ok" for state in services.values()):
            return time.monotonic() - started
        await asyncio.sleep(0.2)
    return None


def row(phase: str, step: Step, seconds: float) -> str:
    latencies = sorted(value for values in step.latencies.values() for value in values)
    statuses: dict[str, int] = {}
    for counter in step.statuses.values():
        for status, count in counter.items():
            statuses[status] = statuses.get(status, 0) + count
    if not latencies:
        return f"  {phase:<10} no answers"
    shares = "  ".join(f"p{int(s * 100)} {percentile(latencies, s):7.0f} ms" for s in (0.5, 0.95))
    told = ", ".join(f"{status}x{count}" for status, count in sorted(statuses.items()))
    return f"  {phase:<10} {len(latencies) / seconds:6.1f} rps  {shares}  {told}"


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--people", type=int, default=10)
    parser.add_argument("--seconds", type=float, default=10)
    parser.add_argument("--services", default="database,valkey,cache")
    parser.add_argument("--faults", default="refuse,hang,slow")
    options = parser.parse_args()

    services = proxies()
    servers = [await service.start() for service in services]
    print("ready: start the API with the LOAD_*_PORT variables", flush=True)
    if await until_well(120) is None:
        raise SystemExit("the API did not become ready")
    for service in services:
        if service.name not in options.services.split(","):
            continue
        for fault in options.faults.split(","):
            print(f"{service.name} {fault}", flush=True)
            print(row("before", await work(options.people, 4), 4), flush=True)
            service.become(fault)
            during = asyncio.create_task(work(options.people, options.seconds))
            await asyncio.sleep(options.seconds / 2)
            (alive, _), (ready, states) = await probe("livez"), await probe("readyz")
            step = await during
            print(row("during", step, options.seconds), flush=True)
            service.become("ok")
            back = await until_well()
            told = ", ".join(name for name, state in states.items() if state != "ok") or "nothing"
            print(f"  livez {alive}, readyz {ready}, reported broken: {told}", flush=True)
            well = "not well in 60 s" if back is None else f"well again in {back:.1f} s"
            print(f"  {well}", flush=True)
            print(row("after", await work(options.people, 4), 4), flush=True)
    for server in servers:
        server.close()


if __name__ == "__main__":
    asyncio.run(main())
