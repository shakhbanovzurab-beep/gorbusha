"""`python -m tests.evals.leo.live`: the trade suite with a real model over a test slot.

The world lives in a claimed slot of the test databases (ADR 0009), never in development's or
production's: the harness refuses any other target, and the slot is emptied after the run. The
model's key comes from the environment and is spent only here. A budget in US dollars stops the
run before the next scenario once it is reached.
"""

import argparse
import asyncio
import json
import logging
import os
import sys
import time
from collections.abc import AsyncIterator, Mapping, Sequence
from contextlib import asynccontextmanager
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from typing import Final

import httpx
import structlog

from gorbusha.core.ai.pricing.sync import price_sync_handler
from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.features.analytics.contracts.maintenance import ANALYTICS_MAINTENANCE
from tests.evals.leo.bench import LeoBench, leo_bench
from tests.evals.leo.cases import STORE_SIDE, Case, judge
from tests.evals.leo.cases_store import STORE_CASES
from tests.evals.leo.cases_supplier import SUPPLIER_CASES
from tests.evals.leo.long_tasks import LONG_TASKS, play_long
from tests.evals.leo.report import Outcome, lines, long_row, write
from tests.evals.leo.seeding import Seeded, seed_person, seed_world
from tests.evals.leo.world import NORTHLINE, STORE
from tests.harness.guards import ensure_safe_targets
from tests.harness.migrations import clear_database, migrate_slot, unmigrate_slot
from tests.harness.run_slot import RunSlot, open_run_slot
from tests.harness.settings import HarnessSettings
from tests.harness.shared_services import slot_database

CASES: Final = (*STORE_CASES, *SUPPLIER_CASES)
PASSED_ON: Final = (
    "OPENROUTER_API_KEY", "AGENT_STANDARD_MODEL", "AGENT_STANDARD_FALLBACK_MODEL",
    "AI_MODEL_CONTEXT_TOKENS", "AI_MODEL_PROVIDERS", "AI_MAX_CONTEXT_TOKENS", "AI_EMBEDDING_MODEL",
)  # fmt: skip
PROJECTED: Final = timedelta(days=60)


@asynccontextmanager
async def claimed_slot(settings: HarnessSettings) -> AsyncIterator[RunSlot]:
    """A slot at the schema's head, emptied and returned to its base after the run."""
    slot = await open_run_slot(settings, range(1, settings.database_slots + 1))
    number, services = slot.claimed.number, settings.services
    try:
        await migrate_slot(slot.claimed)
        try:
            yield slot
        finally:
            await clear_database(slot.claimed)
            await unmigrate_slot(slot.claimed)
            for target in (services.valkey, services.cache):
                async with slot_database(target, number):
                    pass
    finally:
        await slot.claimed.release()


@asynccontextmanager
async def trading(
    slot: RunSlot, settings: HarnessSettings, overrides: Mapping[str, str]
) -> AsyncIterator[tuple[LeoBench, Seeded]]:
    """The bench with the world seeded and its analytics projected; the caller names the model
    and its key, so that a test never reads a real one."""
    async with leo_bench(slot, settings, overrides) as bench:
        services = bench.platform.services
        seeded = await seed_world(services.transactions)
        await services.ports.get(ANALYTICS_MAINTENANCE).rebuild(PROJECTED.days)
        yield bench, seeded


async def play(bench: LeoBench, seeded: Seeded, case: Case, language: str) -> Outcome:
    """One scenario in a new thread, as a person of its side."""
    side = seeded.accounts[STORE if case.side == STORE_SIDE else NORTHLINE.name]
    account = await seed_person(bench.platform.services.transactions, side)
    bench.languages.by_person[account.user] = language
    thread = await bench.thread(account.user, account.org)
    question = case.questions[language]
    trace = await bench.ask(account.user, thread, question, case.page)
    return Outcome(case, language, trace, judge(case, (question, language), trace))


async def play_all(
    bench: LeoBench, seeded: Seeded, plan: Sequence[tuple[Case, str]], limits: tuple[int, Decimal]
) -> list[Outcome]:
    """Readers side by side, writers one by one after them, within the budget."""
    at_once, budget = limits
    gate, outcomes = asyncio.Semaphore(at_once), list[Outcome]()

    async def one(case: Case, language: str) -> None:
        async with gate:
            if sum((each.trace.cost for each in outcomes), Decimal(0)) >= budget:
                return
            outcomes.append(await play(bench, seeded, case, language))

    await asyncio.gather(*(one(*each) for each in plan if not each[0].writes))
    for each in plan:
        if each[0].writes:
            await one(*each)
    order = {(case.id, language): place for place, (case, language) in enumerate(plan)}
    return sorted(outcomes, key=lambda each: order[each.case.id, each.language])


def arguments() -> argparse.Namespace:
    """What the engineer asked for."""
    parser = argparse.ArgumentParser(prog="tests.evals.leo.live")
    parser.add_argument("--case", action="append", default=[], help="a scenario by id")
    parser.add_argument("--language", action="append", default=[], help="ru if omitted")
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--budget", type=Decimal, default=Decimal("0.15"), help="US dollars")
    parser.add_argument("--long", action="append", default=[], help="a long task by id, or all")
    parser.add_argument("--report", type=Path, required=True)
    return parser.parse_args()


async def main() -> int:
    """Seed, play, report, clean."""
    asked = arguments()
    structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(logging.WARNING))
    settings = HarnessSettings.from_environ(os.environ)
    ensure_safe_targets(settings, os.environ)
    languages = asked.language or ["ru"]
    plan = [
        (case, language)
        for case in CASES
        if case.id in asked.case or not (asked.case or asked.long)
        for language in languages
        if language in case.questions
    ]
    real = {name: value for name in PASSED_ON if (value := os.environ.get(name))}
    async with (
        claimed_slot(settings) as slot,
        trading(slot, settings, real) as (bench, seeded),
    ):
        async with httpx.AsyncClient() as client:
            # Без цены модели порт ИИ вызов не пропускает: цены — из публичного списка.
            prices = price_sync_handler(bench.platform.services.transactions, client)
            await prices.handle(ScopedTaskPayload())
        started = time.monotonic()
        outcomes = await play_all(bench, seeded, plan, (asked.concurrency, asked.budget))
        long = [
            await play_long(bench, seeded, task)
            for task in LONG_TASKS
            if task.id in asked.long or "all" in asked.long
        ]
        about = {
            "model": os.environ.get("AGENT_STANDARD_MODEL"), "planned": len(plan),
            "seconds": round(time.monotonic() - started, 1), "long": [long_row(p) for p in long],
        }  # fmt: skip
        summary = write(outcomes, asked.report, about)
    sys.stdout.write("\n".join(lines(outcomes)) + "\n")
    sys.stdout.write(json.dumps(summary, ensure_ascii=False, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
