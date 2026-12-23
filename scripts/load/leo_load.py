"""Load runs of Leo against the stand of `scripts/load/stand.sh`: whole turns at a steady rate.

Turns arrive at a fixed rate, whatever the platform manages, as people do. Each is one question in a
workspace thread with a history of 100 messages; the client reads its stream to the end. A run is a
list of steps `turns-a-second:seconds`. For each step it prints how the turns ended, the times a
person sees, and what a turn cost: processor and memory of each process, database transactions,
Valkey commands and memory. The platform's own time and the pickup come from the runs' rows.

    scripts/load/stand.sh up
    uv run python ../scripts/load/leo_model.py &                      (from backend/)
    export LOAD_MODEL_URL=http://127.0.0.1:18090/
    scripts/load/stand.sh api
    LOAD_OPS_PORT=19181 scripts/load/stand.sh workers agent
    scripts/load/stand.sh leo --steps 3.6:60,8:60 --process api=PID --process worker=PID

It signs access tokens with the development key of `.env.example` and its addresses are loopback
only, so it cannot reach any other installation.
"""

import argparse
import asyncio
import json
import os
import statistics
import sys
import time
import uuid
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import aiohttp
import psycopg
from commerce_load import BASE, KEY, STORES, Process, percentile, seeded
from redis.asyncio import Redis

from gorbusha.features.identity.domain.tokens import AccessClaims
from gorbusha.features.identity.infrastructure.token_codec import TokenCodec

HISTORY = 100
QUESTION = "Что продавалось лучше всего за последние 30 дней?"
ENDS = {"run.completed", "run.failed", "run.paused"}
SEED = """
INSERT INTO agent_messages (id, created_at, thread_id, user_id, role, status, text, tokens)
SELECT gen_random_uuid(), now() - m * interval '1 minute', t.id, t.user_id,
       CASE WHEN m %% 2 = 0 THEN 'user' ELSE 'assistant' END,
       CASE WHEN m %% 2 = 0 THEN NULL ELSE 'done' END,
       repeat('Обсуждали закупку и остатки магазина. ', 6), 60
FROM agent_threads AS t CROSS JOIN generate_series(1, %(history)s) AS m
WHERE NOT EXISTS (SELECT FROM agent_messages x WHERE x.thread_id = t.id)
"""
# Без согласия на передачу за границу ход не доходит до модели.
CONSENTS = """
INSERT INTO user_consents (id, user_id, kind, granted, version, source)
SELECT gen_random_uuid(), u.id, 'cross_border', true, 'load', 'settings' FROM users u
WHERE u.email LIKE '%%@load.invalid'
  AND NOT EXISTS (SELECT FROM user_consents c WHERE c.user_id = u.id AND c.kind = 'cross_border')
"""
# Модель без цены платформа не зовёт; цена двойника ничего не стоит и ничего не значит.
PRICES = """
INSERT INTO provider_prices (id, provider, model, unit, price_usd, effective_from, source)
SELECT gen_random_uuid(), 'openrouter', m, u, 0.0000003, now() - interval '1 day', 'operator'
FROM unnest(%(models)s::text[]) m
CROSS JOIN unnest(ARRAY['input_token', 'cached_input_token', 'output_token']) u
WHERE NOT EXISTS (SELECT FROM provider_prices p WHERE p.model = m AND p.unit = u)
"""
MODELS = ("AGENT_STANDARD_MODEL", "AGENT_STANDARD_FALLBACK_MODEL", "AGENT_UTILITY_MODEL")
RUNS = """
SELECT count(*), percentile_cont(0.5) WITHIN GROUP (ORDER BY overhead_ms),
       percentile_cont(0.95) WITHIN GROUP (ORDER BY overhead_ms)
FROM agent_runs WHERE id = ANY(%s) AND overhead_ms IS NOT NULL
"""


@dataclass
class Turns:
    """What the people of one step saw, in seconds."""

    first_event: list[float] = field(default_factory=list)
    first_text: list[float] = field(default_factory=list)
    whole: list[float] = field(default_factory=list)
    ends: Counter[str] = field(default_factory=Counter)
    runs: list[uuid.UUID] = field(default_factory=list)


@dataclass(frozen=True)
class Costs:
    """The counters of the stand's servers at one moment."""

    transactions: int
    commands: Counter[str]
    valkey_mb: float
    cpu: dict[str, float]


def headers(store: int) -> dict[str, str]:
    """The signed request headers of one seeded store's owner."""
    now = datetime.now(UTC)
    claims = AccessClaims(seeded(f"store-user-{store}"), 0, now, now + timedelta(hours=2))
    token = TokenCodec((KEY,)).encode_access(claims)
    return {"Authorization": f"Bearer {token}", "Idempotency-Key": uuid.uuid4().hex}


async def open_threads(http: aiohttp.ClientSession, count: int) -> list[tuple[int, str]]:
    """A workspace thread for each of the first stores, with its history."""
    threads = []
    for store in range(1, count + 1):
        scope = {"kind": "workspace", "workspace_id": str(seeded(f"store-org-{store}"))}
        async with http.post(
            f"{BASE}/v1/agent/threads", json={"scope": scope}, headers=headers(store)
        ) as answer:
            answer.raise_for_status()
            threads.append((store, (await answer.json())["id"]))
    with psycopg.connect(os.environ["LOAD_ADMIN_URL"]) as connection:
        connection.execute(CONSENTS, {})
        models = sorted({os.environ[name] for name in MODELS if os.environ.get(name)})
        connection.execute(PRICES, {"models": models})
        connection.execute(SEED, {"history": HISTORY})
        connection.execute("ANALYZE agent_threads")
        connection.execute("ANALYZE agent_messages")
    return threads


async def turn(http: aiohttp.ClientSession, store: int, thread: str, seen: Turns) -> None:
    """One question and its stream to the end."""
    asked, event = time.perf_counter(), ""
    spoke = False
    url = f"{BASE}/v1/agent/threads/{thread}/turns"
    try:
        async with http.post(url, json={"text": QUESTION}, headers=headers(store)) as answer:
            if answer.status != 200:
                code = (await answer.json())["error"]["code"]
                seen.ends[f"{answer.status} {code}"] += 1
                return
            async for raw in answer.content:
                line = raw.decode().rstrip()
                if line.startswith("event: "):
                    event = line.removeprefix("event: ")
                elif line.startswith("data: "):
                    now = time.perf_counter() - asked
                    if event == "run.started":
                        seen.first_event.append(now)
                        seen.runs.append(uuid.UUID(json.loads(line[6:])["run_id"]))
                    elif event == "text.delta" and not spoke:
                        spoke = True
                        seen.first_text.append(now)
                    elif event in ENDS:
                        seen.whole.append(now)
                        seen.ends[event] += 1
                        return
        seen.ends["stream ended early"] += 1
    except (aiohttp.ClientError, TimeoutError) as error:
        seen.ends[type(error).__name__] += 1


async def costs(valkey: Redis, processes: dict[str, Process]) -> Costs:
    """Read the counters."""
    with psycopg.connect(os.environ["LOAD_ADMIN_URL"]) as connection:
        row = connection.execute(
            "SELECT xact_commit + xact_rollback FROM pg_stat_database"
            " WHERE datname = current_database()"
        ).fetchone()
    stats, memory = await valkey.info("commandstats"), await valkey.info("memory")
    return Costs(
        transactions=int(row[0]) if row else 0,
        commands=Counter(
            {name.removeprefix("cmdstat_"): int(row["calls"]) for name, row in stats.items()}
        ),
        valkey_mb=memory["used_memory"] / 1024 / 1024,
        cpu={name: process.cpu_seconds() for name, process in processes.items()},
    )


def show(label: str, values: list[float]) -> str:
    """Median, 95th percentile and the largest of the seconds, in milliseconds."""
    ordered = sorted(values) or [0.0]
    middle, high, largest = statistics.median(ordered), percentile(ordered, 0.95), ordered[-1]
    return (
        f"  {label:<22}p50 {middle * 1000:>7.0f} ms  p95 {high * 1000:>7.0f} ms"
        f"  max {largest * 1000:>7.0f} ms"
    )


async def step(
    http: aiohttp.ClientSession,
    threads: list[tuple[int, str]],
    pace: tuple[float, float],
    stand: tuple[Redis, dict[str, Process]],
) -> None:
    """Turns at a steady rate, then what they saw and cost."""
    (rate, seconds), (valkey, processes) = pace, stand
    seen, tasks = Turns(), []
    before, started = await costs(valkey, processes), time.perf_counter()
    for number in range(int(rate * seconds)):
        await asyncio.sleep(max(0.0, started + number / rate - time.perf_counter()))
        store, thread = threads[number % len(threads)]
        tasks.append(asyncio.create_task(turn(http, store, thread, seen)))
    await asyncio.gather(*tasks)
    elapsed = time.perf_counter() - started
    # Статистика базы и строки ходов дописываются чуть позже конца потока.
    await asyncio.sleep(2)
    after, turns = await costs(valkey, processes), len(tasks)
    with psycopg.connect(os.environ["LOAD_ADMIN_URL"]) as connection:
        row = connection.execute(RUNS, (seen.runs,)).fetchone()
    print(f"== {rate} turns/s for {seconds:.0f} s: {turns} turns, {dict(seen.ends)}")
    print(show("first event", seen.first_event))
    print(show("first text", seen.first_text))
    print(show("whole turn", seen.whole))
    if row and row[0]:
        print(f"  {'platform itself':<22}p50 {row[1]:>7.0f} ms  p95 {row[2]:>7.0f} ms  n {row[0]}")
    for name, process in processes.items():
        spent = after.cpu[name] - before.cpu[name]
        print(
            f"  {name:<22} {spent / turns * 1000:>5.0f} ms of CPU a turn, {spent / elapsed:.0%}"
            f" of a core, rss {process.memory_mb():.0f} MB,"
            f" peak {process.memory_mb('VmHWM'):.0f} MB"
        )
    sent = after.commands - before.commands
    often = ", ".join(f"{name} {count / turns:.0f}" for name, count in sent.most_common(6))
    print(
        f"  a turn: {(after.transactions - before.transactions) / turns:.1f} transactions,"
        f" {sent.total() / turns:.0f} Valkey commands ({often});"
        f" Valkey {before.valkey_mb:.1f} -> {after.valkey_mb:.1f} MB",
        flush=True,
    )


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", required=True, help="turns-a-second:seconds,…")
    parser.add_argument("--process", action="append", default=[], metavar="NAME=PID")
    parser.add_argument("--stores", type=int, default=STORES)
    args = parser.parse_args()
    named = (part.split("=") for part in args.process)
    processes = {name: Process(int(pid)) for name, pid in named}
    valkey = Redis.from_url(os.environ["VALKEY_URL"])
    timeout = aiohttp.ClientTimeout(total=180)
    async with aiohttp.ClientSession(
        connector=aiohttp.TCPConnector(limit=0), timeout=timeout, read_bufsize=2**20
    ) as http:
        threads = await open_threads(http, args.stores)
        for part in args.steps.split(","):
            rate, seconds = (float(value) for value in part.split(":"))
            await step(http, threads, (rate, seconds), (valkey, processes))
    await valkey.aclose()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
