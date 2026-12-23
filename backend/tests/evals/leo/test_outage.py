"""Valkey going away in the middle of an answer costs the person nothing but a pause.

The events, the leases, the queue and the frames live in Valkey; the answer lives in the
database. Every client of the process loses the server at once, in the middle of a sentence.
"""

import asyncio

import pytest

from gorbusha.features.agent.domain.eval_cases import EvalCall, EvalRound
from tests.evals.leo.bench import LeoBench
from tests.evals.leo.faults import Blackout, Outage
from tests.evals.leo.seeding import Seeded, seed_person
from tests.evals.leo.turns import Trace
from tests.evals.leo.world import STORE
from tests.features.billing.people_bench import bearer

STOCK = EvalRound(calls=(EvalCall(tool="inventory.products", arguments={"query": "AirPods"}),))
ANSWER = "Twenty are left."


async def asked(
    world: tuple[LeoBench, Seeded], outage: Outage, seconds: float | None
) -> tuple[Trace, Blackout, dict[str, object]]:
    """One question with the outage in its answer: its trace, the model, the kept answer."""
    bench, seeded = world
    person = await seed_person(bench.platform.services.transactions, seeded.accounts[STORE])
    thread = await bench.thread(person.user, person.org)
    model = Blackout(outage, STOCK, seconds=seconds)
    bench.model.double = lambda _: model
    asking = asyncio.create_task(
        bench.ask(person.user, thread, "How many AirPods are left?", "/store/my-products")
    )
    if seconds is None:
        # Valkey возвращается, когда ход уже должен был кончиться без него.
        await asyncio.wait_for(outage.gone.wait(), 30)
        await asyncio.sleep(3)
        outage.gone.clear()
    trace = await asyncio.wait_for(asking, 60)
    answer = await bench.http.get(
        f"/v1/agent/threads/{thread}/messages", headers=bearer(person.user)
    )
    [kept] = [item for item in answer.json()["items"] if item["role"] == "assistant"]
    return trace, model, kept


@pytest.mark.parametrize("seconds", [1.0, None])
async def test_an_answer_outlives_an_outage_of_valkey(
    world: tuple[LeoBench, Seeded], monkeypatch: pytest.MonkeyPatch, seconds: float | None
) -> None:
    outage = Outage(monkeypatch)

    trace, model, kept = await asked(world, outage, seconds)

    assert outage.refused > 0, "the outage was felt"
    assert (kept["status"], kept["text"]) == ("done", ANSWER)
    assert (trace.outcome, trace.answer) == ("answered", ANSWER)
    numbers = [event.seq for _, event in trace.events]
    assert numbers == list(range(1, len(numbers) + 1)), "no event is lost or told twice"
    assert trace.tools == ("inventory.products",)
    assert model.asked == 2
