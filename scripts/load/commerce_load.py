"""Load runs of the trading space against the stand of `scripts/load/stand.sh`.

Every scenario keeps a number of people working at once: each sends a request, waits for the
answer and sends the next one. A run is a list of steps `people:seconds`, so one command covers
a baseline (`10:20`), a ramp to the limit (`5:10,20:10,50:10,100:10`), a spike
(`5:10,150:10,5:10`) and a soak (`20:600`). For each step and route it prints the throughput and
p50/p95/p99 with every status code, and the memory and processor time of the API process.

    uv run python ../scripts/load/commerce_load.py --scenario reads --steps 10:20,50:20
    uv run python ../scripts/load/commerce_load.py --scenario trade --steps 20:20
    uv run python ../scripts/load/commerce_load.py --scenario market --steps 20:10 --json out.json

Run it from `backend/`: it signs access tokens for the seeded accounts with the development key
of `.env.example`, so it cannot reach any other installation. The addresses are loopback only.
"""

import argparse
import asyncio
import json
import os
import random
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from hashlib import md5
from pathlib import Path
from uuid import UUID

import aiohttp
from pydantic import SecretStr

from gorbusha.features.identity.domain.tokens import AccessClaims
from gorbusha.features.identity.infrastructure.token_codec import TokenCodec
from gorbusha.features.identity.settings import TokenKey

BASE = f"http://127.0.0.1:{os.environ.get('LOAD_HTTP_PORT', '18080')}"
KEY = TokenKey("dev", SecretStr("development-signing-key-not-for-staging-or-production"))
STORES = int(os.environ.get("LOAD_STORES", "200"))
PRODUCTS = int(os.environ.get("LOAD_PRODUCTS", "3000"))
ORDERS = int(os.environ.get("LOAD_ORDERS", "40000"))
SUPPLIERS = 4
WORDS = ("Apple", "Samsung 256", "Model 77", "Dyson", "Xiaomi Black", "SKU-2-15", "JBL", "1TB")
DELIVERY = ("processing", "packed", "shipped", "delivered")
TICKS = os.sysconf("SC_CLK_TCK")


def seeded(name: str) -> UUID:
    """The identifier `seed.sql` gives to this name."""
    return UUID(md5(name.encode(), usedforsecurity=False).hexdigest())


@dataclass
class Step:
    """Measurements of one step, by route."""

    latencies: dict[str, list[float]] = field(default_factory=lambda: defaultdict(list))
    statuses: dict[str, Counter[str]] = field(default_factory=lambda: defaultdict(Counter))


class Client:
    """Signed requests for one seeded account, measured under a route name."""

    def __init__(self, http: aiohttp.ClientSession, step: Step, kind: str, number: int) -> None:
        now = datetime.now(UTC)
        claims = AccessClaims(seeded(f"{kind}-user-{number}"), 0, now, now + timedelta(hours=2))
        token = TokenCodec((KEY,)).encode_access(claims)
        self._http = http
        self._step = step
        self._headers = {"Authorization": f"Bearer {token}", "X-Portal-Role": kind}

    async def fetch(self, route: str, path: str) -> None:
        """One large answer, read as it came: unpacking megabytes would measure this client."""
        started = time.perf_counter()
        headers = {**self._headers, "Accept-Encoding": "gzip"}
        try:
            async with self._http.get(BASE + path, headers=headers, auto_decompress=False) as reply:
                async for _ in reply.content.iter_any():
                    pass
                status = str(reply.status)
        except (aiohttp.ClientError, TimeoutError) as error:
            status = type(error).__name__
        self._step.latencies[route].append((time.perf_counter() - started) * 1000)
        self._step.statuses[route][status] += 1

    async def call(self, route: str, method: str, path: str, body: object = None) -> object:
        """One request; the answer is parsed only when it succeeded."""
        started = time.perf_counter()
        try:
            async with self._http.request(
                method, BASE + path, json=body, headers=self._headers
            ) as response:
                payload = await response.read()
                status = str(response.status)
        except (aiohttp.ClientError, TimeoutError) as error:
            payload, status = b"", type(error).__name__
        self._step.latencies[route].append((time.perf_counter() - started) * 1000)
        self._step.statuses[route][status] += 1
        return json.loads(payload) if status in {"200", "201"} and payload else None

    async def listen(self, route: str, path: str) -> None:
        """Hold a live stream open; its status and the time to its headers are measured."""
        started = time.perf_counter()
        async with self._http.get(
            BASE + path, headers=self._headers, timeout=aiohttp.ClientTimeout(total=None)
        ) as response:
            self._step.latencies[route].append((time.perf_counter() - started) * 1000)
            self._step.statuses[route][str(response.status)] += 1
            async for _ in response.content.iter_any():
                pass


Work = Callable[[aiohttp.ClientSession, Step], Awaitable[None]]


async def market(http: aiohttp.ClientSession, step: Step) -> None:
    """A store browses the market: pages, search, filters, one product."""
    store = Client(http, step, "store", random.randint(1, STORES))
    pick = random.random()
    if pick < 0.4:
        await store.call("market page", "GET", "/v1/catalog/market?limit=50")
    elif pick < 0.7:
        word = random.choice(WORDS).replace(" ", "%20")
        await store.call("market search", "GET", f"/v1/catalog/market?limit=50&q={word}")
    elif pick < 0.8:
        await store.call("market suppliers", "GET", "/v1/catalog/market/suppliers")
    else:
        product = seeded(f"listing-{random.randint(1, SUPPLIERS)}-{random.randint(1, PRODUCTS)}")
        await store.call("market product", "GET", f"/v1/catalog/market/{product}")


async def reads(http: aiohttp.ClientSession, step: Step) -> None:
    """The usual mix of both cabinets."""
    if random.random() < 0.55:
        await market(http, step)
        return
    pick = random.random()
    if pick < 0.6:
        store = Client(http, step, "store", random.randint(1, STORES))
        if pick < 0.2:
            await store.call("store orders", "GET", "/v1/orders")
        elif pick < 0.35:
            await store.call("store dashboard", "GET", "/v1/analytics/store?period=30")
        elif pick < 0.45:
            await store.call("store products", "GET", "/v1/store/products?limit=50")
        else:
            await store.call("store sales", "GET", "/v1/sales?period=30&limit=50")
        return
    supplier = Client(http, step, "supplier", random.randint(1, SUPPLIERS))
    if pick < 0.75:
        await supplier.call("supplier products", "GET", "/v1/catalog/products?limit=50")
    elif pick < 0.85:
        await supplier.call("supplier dashboard", "GET", "/v1/analytics/dashboard?period=month")
    elif pick < 0.95:
        await supplier.call("supplier orders", "GET", "/v1/orders")
    else:
        await supplier.call("supplier catalogue analytics", "GET", "/v1/catalog/analytics")


async def orders(http: aiohttp.ClientSession, step: Step) -> None:
    """The orders screens of both sides, refreshed as the cabinet refreshes them."""
    kind = "supplier" if random.random() < 0.3 else "store"
    last = SUPPLIERS if kind == "supplier" else STORES
    person = Client(http, step, kind, random.randint(1, last))
    await person.call(f"{kind} orders", "GET", "/v1/orders")


async def bulk(http: aiohttp.ClientSession, step: Step) -> None:
    """The whole market at once, as the cabinet loads it for instant filters."""
    store = Client(http, step, "store", random.randint(1, STORES))
    await store.fetch("market bulk", "/api/v2/catalog/market/bulk")


async def trade(http: aiohttp.ClientSession, step: Step) -> None:
    """A store orders scarce goods of two suppliers; each supplier carries its order to an end.

    Every button is pressed twice at once, as an impatient person or a repeated request does:
    one press must win and the other must change nothing. `invariants.sql` checks the stock.
    """
    store = Client(http, step, "store", random.randint(1, STORES))
    draft = await store.call("draft open", "POST", "/v1/drafts")
    if not isinstance(draft, dict):
        return
    lines = [
        {
            "supplier_id": str(seeded(f"supplier-org-{number}")),
            "product_id": str(seeded(f"product-{number}-{product}")),
            "quantity": random.randint(1, 5),
        }
        for number in random.sample(range(1, SUPPLIERS + 1), 2)
        for product in random.sample(range(1, 21), 3)
    ]
    await store.call("draft items", "POST", f"/v1/drafts/{draft['id']}/items", {"items": lines})
    sending = f"/v1/drafts/{draft['id']}/send"
    presses = await asyncio.gather(*(store.call("draft send", "POST", sending) for _ in range(2)))
    orders_sent = {
        order["id"]: order["supplier_id"]
        for sent in presses
        if isinstance(sent, dict)
        for order in sent["items"]
    }
    for order_id, supplier_id in orders_sent.items():
        number = next(
            index
            for index in range(1, SUPPLIERS + 1)
            if str(seeded(f"supplier-org-{index}")) == supplier_id
        )
        supplier = Client(http, step, "supplier", number)
        cancelled = random.random() < 0.3
        path = f"/v1/orders/{order_id}/transition"
        for status in ("processing", "cancelled") if cancelled else DELIVERY:
            twice = (
                supplier.call(f"order {status}", "POST", path, {"status": status}) for _ in range(2)
            )
            await asyncio.gather(*twice)


# Что открытая вкладка кабинета спрашивает сама и как часто, в секундах
# (frontend: shell/model/navigation-counts.ts, calendar/model/use-calendar-reminders.ts).
TAB_POLLS = {
    "/v1/conversations": 60,
    "/v1/orders/counts": 60,
    "/v1/mail/folders": 30,
    "/v1/sales?period=30&limit=1": 30,
    "/v1/calendar/reminders": 30,
}
# Раз в столько секунд человек сам что-то открывает: рынок, заказы, продажи, сводку.
ACTION_EVERY = 20


async def cabinet(http: aiohttp.ClientSession, step: Step) -> None:
    """One request of an open tab: its own polling, or its person at work now and then."""
    rates = {path: 1 / every for path, every in TAB_POLLS.items()} | {"act": 1 / ACTION_EVERY}
    path = random.choices(list(rates), weights=list(rates.values()))[0]
    if path == "act":
        await reads(http, step)
        return
    # Вкладок поставщиков столько же, сколько самих поставщиков на 200 магазинов.
    supplier = "sales" not in path and random.random() < SUPPLIERS / (STORES + SUPPLIERS)
    kind, last = ("supplier", SUPPLIERS) if supplier else ("store", STORES)
    person = Client(http, step, kind, random.randint(1, last))
    await person.call(f"{kind} poll {path.split('?')[0]}", "GET", path)


def pause_of_a_tab() -> float:
    """Seconds until the next request of one open tab."""
    return random.expovariate(sum(1 / every for every in TAB_POLLS.values()) + 1 / ACTION_EVERY)


SCENARIOS: dict[str, Work] = {
    "cabinet": cabinet,
    "market": market,
    "reads": reads,
    "bulk": bulk,
    "orders": orders,
    "trade": trade,
}


def percentile(ordered: list[float], share: float) -> float:
    return ordered[min(len(ordered) - 1, round((len(ordered) - 1) * share))]


@dataclass(frozen=True)
class Process:
    """Memory and processor time of the API process, when its id is known."""

    pid: int | None

    def cpu_seconds(self) -> float:
        if self.pid is None:
            return 0.0
        fields = Path(f"/proc/{self.pid}/stat").read_text().rsplit(") ", 1)[1].split()
        return (int(fields[11]) + int(fields[12])) / TICKS

    def memory_mb(self, counter: str = "VmRSS") -> float:
        if self.pid is None:
            return 0.0
        status = Path(f"/proc/{self.pid}/status").read_text()
        return int(status.split(f"{counter}:")[1].split()[0]) / 1024


async def follow_orders(http: aiohttp.ClientSession, step: Step, number: int) -> None:
    """The live order stream every open cabinet holds; cancelled with the step."""
    store = Client(http, step, "store", 1 + number % STORES)
    await store.listen("orders stream", "/v1/orders/events")


async def run_step(work: Work, people: int, seconds: float) -> Step:
    step = Step()
    deadline = time.monotonic() + seconds
    timeout = aiohttp.ClientTimeout(total=30)
    async with aiohttp.ClientSession(
        connector=aiohttp.TCPConnector(limit=0), timeout=timeout
    ) as http:
        tabs = range(people) if work is cabinet else ()
        streams = [asyncio.create_task(follow_orders(http, step, tab)) for tab in tabs]

        async def person() -> None:
            while time.monotonic() < deadline:
                if work is cabinet:
                    await asyncio.sleep(min(pause_of_a_tab(), deadline - time.monotonic()))
                    if time.monotonic() >= deadline:
                        return
                await work(http, step)

        await asyncio.gather(*(person() for _ in range(people)))
        for stream in streams:
            stream.cancel()
        await asyncio.gather(*streams, return_exceptions=True)
    return step


def report(step: Step, seconds: float) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    everything = [value for values in step.latencies.values() for value in values]
    routes = [("ALL", everything), *sorted(step.latencies.items())]
    for route, values in routes:
        ordered = sorted(values)
        if not ordered:
            continue
        counts = step.statuses[route] if route != "ALL" else sum(step.statuses.values(), Counter())
        rows.append(
            {
                "route": route,
                "requests": len(ordered),
                "rps": round(len(ordered) / seconds, 1),
                "p50": round(percentile(ordered, 0.5), 1),
                "p95": round(percentile(ordered, 0.95), 1),
                "p99": round(percentile(ordered, 0.99), 1),
                "max": round(ordered[-1], 1),
                "statuses": dict(counts),
            }
        )
    return rows


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=sorted(SCENARIOS), required=True)
    parser.add_argument("--steps", required=True, help="people:seconds,people:seconds…")
    parser.add_argument("--pid", type=int, help="the API process to measure")
    parser.add_argument("--json", type=Path, help="write the measurements here")
    parser.add_argument("--brief", action="store_true", help="print only the totals of a step")
    parser.add_argument(
        "--order-poll",
        metavar="PATH=SECONDS",
        help="the menu badge's request in `cabinet`, to compare with an older version",
    )
    args = parser.parse_args()
    if args.order_poll:
        path, every = args.order_poll.split("=")
        del TAB_POLLS["/v1/orders/counts"]
        TAB_POLLS[path] = int(every)
    process, results = Process(args.pid), []
    random.seed(7)
    for part in args.steps.split(","):
        people, seconds = int(part.split(":")[0]), float(part.split(":")[1])
        before, started = process.cpu_seconds(), time.monotonic()
        step = await run_step(SCENARIOS[args.scenario], people, seconds)
        elapsed = time.monotonic() - started
        cpu = (process.cpu_seconds() - before) / elapsed
        rows = report(step, elapsed)
        results.append(
            {"people": people, "cpu": cpu, "memory_mb": process.memory_mb(), "rows": rows}
        )
        print(
            f"== {people} people, {elapsed:.0f} s, api cpu {cpu:.0%},"
            f" rss {process.memory_mb():.0f} MB, peak {process.memory_mb('VmHWM'):.0f} MB"
        )
        for row in rows[: 1 if args.brief else None]:
            print(
                f"{row['route']:<30}{row['requests']:>7} req {row['rps']:>7} rps"
                f"  p50 {row['p50']:>7}  p95 {row['p95']:>7}  p99 {row['p99']:>7}"
                f"  {row['statuses']}"
            )
    if args.json:
        args.json.write_text(json.dumps(results, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
