"""A small HTTP load probe for the cutover (G10, capacity).

It sends GET requests at a fixed concurrency for a duration and prints status counts and
latency percentiles; exit 1 when p95 exceeds the promised ceiling. Use it against a seeded
staging copy, never against production:

    uv run --with httpx python scripts/load/cabinet_load.py \
        --base-url https://staging.example --path /v1/catalog/market \
        --token "$CABINET_TOKEN" --role store --concurrency 50 --seconds 60 --p95-ms 300

The token is read from the argument or `CABINET_TOKEN`; it is never logged.
"""

import argparse
import asyncio
import os
import statistics
import time
from collections import Counter
from dataclasses import dataclass, field

import httpx

DEFAULT_P95_MS = 300.0


@dataclass
class Result:
    """Measurements of one run."""

    statuses: Counter[int] = field(default_factory=Counter)
    latencies: list[float] = field(default_factory=list)
    failures: int = 0


async def worker(
    client: httpx.AsyncClient,
    url: str,
    headers: dict[str, str],
    deadline: float,
    result: Result,
) -> None:
    while time.monotonic() < deadline:
        started = time.perf_counter()
        try:
            response = await client.get(url, headers=headers)
            result.statuses[response.status_code] += 1
        except httpx.HTTPError:
            result.failures += 1
        result.latencies.append((time.perf_counter() - started) * 1000)


def percentile(values: list[float], share: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, int(round((len(ordered) - 1) * share)))
    return ordered[index]


async def run(args: argparse.Namespace) -> Result:
    token = args.token or os.environ.get("CABINET_TOKEN", "")
    if not token:
        raise SystemExit("a token is required: --token or CABINET_TOKEN")
    headers = {"Authorization": f"Bearer {token}"}
    if args.role:
        headers["X-Portal-Role"] = args.role
    result = Result()
    deadline = time.monotonic() + args.seconds
    limits = httpx.Limits(max_connections=args.concurrency, max_keepalive_connections=args.concurrency)
    async with httpx.AsyncClient(
        base_url=args.base_url.rstrip("/"),
        timeout=args.timeout,
        limits=limits,
        http2=args.http2,
    ) as client:
        await asyncio.gather(
            *(worker(client, args.path, headers, deadline, result) for _ in range(args.concurrency))
        )
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--path", default="/v1/health")
    parser.add_argument("--token", default="")
    parser.add_argument("--role", choices=["supplier", "store"], default="")
    parser.add_argument("--concurrency", type=int, default=10)
    parser.add_argument("--seconds", type=float, default=30)
    parser.add_argument("--timeout", type=float, default=10)
    parser.add_argument("--p95-ms", type=float, default=DEFAULT_P95_MS)
    parser.add_argument("--http2", action="store_true")
    args = parser.parse_args()
    result = asyncio.run(run(args))
    total = len(result.latencies)
    print(f"requests={total} failures={result.failures} statuses={dict(result.statuses)}")
    for label, share in (("p50", 0.50), ("p95", 0.95), ("p99", 0.99)):
        print(f"{label}={percentile(result.latencies, share):.1f} ms")
    print(f"mean={statistics.fmean(result.latencies):.1f} ms" if total else "mean=0 ms")
    return 0 if percentile(result.latencies, 0.95) <= args.p95_ms and not result.failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
