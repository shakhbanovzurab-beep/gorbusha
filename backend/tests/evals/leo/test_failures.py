"""Every injected failure ends in a result or in words the person can read, and writes once.

Real tools over the seeded trade; only the model and the failure itself are made. The rows of
the database, never the answer, say whether anything was written, and how many times.
"""

import asyncio
from typing import NoReturn
from uuid import UUID

import pytest
from pydantic import JsonValue
from sqlalchemy import func, select

from gorbusha.core.ai.errors import AiFailure
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.agent.domain.eval_cases import EvalCall, EvalRound
from gorbusha.features.agent.domain.stream import EventKind
from gorbusha.features.orders.infrastructure.records import Order
from tests.evals.leo.bench import LeoBench
from tests.evals.leo.faults import Break, broken, failing_tool
from tests.evals.leo.seeding import Seeded, seed_person
from tests.evals.leo.turns import Trace
from tests.evals.leo.world import STORE, Account

type World = tuple[LeoBench, Seeded]
STOCK = EvalRound(calls=(EvalCall(tool="inventory.products", arguments={"query": "AirPods"}),))
SAID = EvalRound(say="Twenty are left.")


async def asked(world: World, page: str = "/store/my-products") -> tuple[Account, Trace]:
    """A new person of the store asks one question."""
    bench, seeded = world
    person = await seed_person(bench.platform.services.transactions, seeded.accounts[STORE])
    thread = await bench.thread(person.user, person.org)
    return person, await bench.ask(person.user, thread, "How many AirPods are left?", page)


async def orders_of(bench: LeoBench, account: Account) -> int:
    """How many orders the store has."""
    transactions = bench.platform.services.transactions
    async with transactions.begin(TenancyScope(account.user, account.org)) as session:
        own = select(func.count()).select_from(Order).where(Order.org_id == account.org)
        return int(await session.scalar(own) or 0)


def purchase(supplier: UUID, product: UUID) -> EvalRound:
    """Ten Smart Bands from one supplier: an order the person must approve."""
    line: JsonValue = {
        "supplier_id": str(supplier), "product_id": str(product),
        "quantity": 10, "price": "2900.00",
    }  # fmt: skip
    return EvalRound(calls=(EvalCall(tool="orders.purchase", arguments={"lines": [line]}),))


async def test_a_provider_that_fails_never_leaves_silence(world: World) -> None:
    bench, _ = world
    model, bench.model.double = broken(STOCK, Break(), SAID)
    _, trace = await asked(world)
    assert (trace.outcome, trace.answer) == ("answered", "Twenty are left.")
    assert trace.tools == ("inventory.products",), "the read is not repeated after the failure"
    assert len(model.asked) == 3

    _, bench.model.double = broken(Break())
    _, trace = await asked(world)
    assert trace.outcome == "model_error"

    _, bench.model.double = broken(Break(failure=AiFailure.RATE_LIMITED))
    _, trace = await asked(world)
    assert trace.outcome == "model_rate_limited"


async def test_a_tool_that_fails_is_told_to_the_model(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    bench, _ = world

    async def fall() -> NoReturn:
        message = "the database went away"
        raise RuntimeError(message)

    async def hang() -> None:
        await asyncio.sleep(60)

    for fault, code in ((fall, "failed"), (hang, "timeout")):
        _, bench.model.double = broken(STOCK, SAID)
        with failing_tool(monkeypatch, "inventory.products", fault) as calls:
            _, trace = await asked(world)
        assert calls == ["inventory.products"]
        assert trace.outcome == "answered"
        assert f'"code":"{code}"' in trace.read()
        assert "went away" not in trace.read()
        assert len(trace.kinds(EventKind.STEP_FAILED)) == 1


async def test_a_card_writes_once_or_never(world: World) -> None:
    bench, seeded = world
    vostok = seeded.accounts["Vostok Trade"].org
    order = purchase(vostok, seeded.products["Vostok Trade", "XMB10"])
    before = await orders_of(bench, seeded.accounts[STORE])

    model, bench.model.double = broken(order)
    person, trace = await asked(world, "/store/orders")
    assert trace.outcome == "paused"
    await bench.decide(person.user, trace, approve=False)
    # Отказ — решение, а не вопрос: ход кончается карточкой «отклонено», модель не спрашивают.
    decided = [event.data["action"] for _, event in trace.kinds(EventKind.ACTION_UPDATED)]
    assert [card["status"] for card in decided if isinstance(card, dict)] == ["rejected"]
    assert (trace.outcome, len(model.asked)) == ("answered", 1)
    assert await orders_of(bench, person) == before

    _, bench.model.double = broken(order, EvalRound(say="The order is placed."))
    person, trace = await asked(world, "/store/orders")
    await bench.decide(person.user, trace, presses=3)
    assert trace.outcome == "answered"
    assert await orders_of(bench, person) == before + 1
