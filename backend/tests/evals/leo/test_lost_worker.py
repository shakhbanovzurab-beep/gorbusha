"""A worker that dies in the middle of a big change leaves neither half a change nor two.

The worst moment is played: the new prices are already stored, and the worker is gone before
it wrote that down. The platform's own sweep finds the run and another worker goes on.
"""

import asyncio
from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

import pytest
from pydantic import JsonValue

from gorbusha.core.agent_tools.bindings import WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolResult
from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.features.agent.application import auto_actions, lost_runs
from gorbusha.features.agent.application.action_execution import apply_write
from gorbusha.features.agent.channels.tasks import SWEEP_LOST_RUNS
from gorbusha.features.agent.domain.action_items import ActionItem
from gorbusha.features.agent.domain.eval_cases import EvalCall, EvalRound
from tests.evals.leo.bench import LeoBench
from tests.evals.leo.faults import broken
from tests.evals.leo.long_tasks import GOODS_PAGE, RAISED, repriced, rows_of
from tests.evals.leo.seeding import Seeded
from tests.evals.leo.shelf import seed_shelf

RULE: JsonValue = {"categories": [RAISED], "price_percent": 10}
RAISE = EvalRound(calls=(EvalCall(tool="inventory.edit", arguments={"rule": RULE}),))


async def test_prices_are_raised_once_though_the_worker_died_after_the_write(
    world: tuple[LeoBench, Seeded], monkeypatch: pytest.MonkeyPatch
) -> None:
    bench, _ = world
    transactions = bench.platform.services.transactions
    store = await seed_shelf(transactions, filed=True, name="Unlucky Shelf")
    thread = await bench.thread(store.user, store.org)
    model, bench.model.double = broken(RAISE, EvalRound(say="The prices are up."))
    stored, keys = asyncio.Event(), list[str]()

    async def dying(
        tool: WriteTool[Any, Any], item: ActionItem, context: ToolContext, key: str
    ) -> tuple[ActionItem, ToolResult[Any] | None]:
        applied = await apply_write(tool, item, context, key)
        keys.append(key)
        if len(keys) == 1:
            stored.set()
            await asyncio.Event().wait()
        return applied

    monkeypatch.setattr(auto_actions, "apply_write", dying)
    monkeypatch.setattr(lost_runs, "LEASE_TTL", timedelta(0))

    asking = asyncio.create_task(bench.ask(store.user, thread, "Raise the cases.", GOODS_PAGE))
    await asyncio.wait_for(stored.wait(), 30)
    [run] = [run for run in bench.traces if run is not None]
    await bench.queue.kill(run, UUID(thread))
    before = {row.sku: row.retail_price for row in await rows_of(transactions, store)}
    await bench.queue.handlers[SWEEP_LOST_RUNS.name].handle(ScopedTaskPayload())
    trace = await asyncio.wait_for(asking, 30)

    def rise(category: str) -> Decimal:
        return Decimal("1.1") if category == RAISED else Decimal(1)

    assert trace.outcome == "answered"
    assert trace.answer == "The prices are up."
    assert len(model.asked) == 2, "the model is not asked again for the change it already chose"
    assert len(keys) == 2, "both workers used the one key"
    assert len(set(keys)) == 1
    assert await repriced(transactions, store, rise) == []
    assert {row.sku: row.retail_price for row in await rows_of(transactions, store)} == before
