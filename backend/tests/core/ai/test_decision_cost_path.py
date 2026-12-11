"""A Jev decision never waits for the cost row: it goes to the record task (ADR 0069 DL-D2).

The call itself reads its price; the write of its cost row is left to the task, so the
decision's latency never carries the row's transaction."""

import httpx

from gorbusha.core.ai.calls import ModelRoute
from tests.core.ai.bench import ai_bench, context, set_prices
from tests.core.ai.test_costs import cost_rows
from tests.core.ai.test_decisions import JEV, SOON, TICKET, recorded
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_a_decision_leaves_its_cost_row_to_the_record_task(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    await set_prices(db.transactions, JEV, input_token="0.000000042", output_token="0")
    bench = ai_bench(db.transactions)
    bench.openrouter.answer("alpha/decisions", httpx.Response(200, json=recorded()))

    await bench.providers.decide(
        context("turn:1:route", consent=True, deadline=SOON), ModelRoute(JEV), TICKET
    )

    assert [name for name, _ in bench.sender.sent] == ["ai.record_cost"]
    assert await cost_rows(run_slot.claimed.connection) == []
