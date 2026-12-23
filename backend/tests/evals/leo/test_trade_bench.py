"""The evaluation's world and bench hold: real tools over the seeded trade, a scripted model.

The scripted model plays the calls a good analyst would make, so the test proves that the
world, the tools and the checks agree: the right calls give the right figures, a wrong figure
is caught, and a written price lands in the database.
"""

import json
from collections.abc import Callable, Sequence

from gorbusha.features.agent.application.eval_model import ScriptedRounds
from gorbusha.features.agent.application.run_engine_parts import ModelStreams
from gorbusha.features.agent.domain.eval_cases import EvalCall, EvalRound
from tests.evals.leo.bench import LeoBench
from tests.evals.leo.cases import Verdict, judge
from tests.evals.leo.live import CASES, play
from tests.evals.leo.seeding import Seeded
from tests.evals.leo.turns import Trace

BY_ID = {case.id: case for case in CASES}
WINDOWS = (
    "SELECT SUM(total) FILTER (WHERE occurred_at >= now() - interval '30 days') AS revenue, "
    "SUM(margin) FILTER (WHERE occurred_at >= now() - interval '30 days') AS margin, "
    "SUM(total) FILTER (WHERE occurred_at < now() - interval '30 days') AS revenue_before "
    "FROM sales WHERE status = 'paid'"
)


def query(sql: str) -> EvalRound:
    """One analytics query."""
    return EvalRound(calls=(EvalCall(tool="analytics.query", arguments={"sql": sql}),))


def scripted(rounds: Sequence[EvalRound]) -> Callable[[ModelStreams], ModelStreams]:
    """The rounds in order, whatever model stands behind."""
    model = ScriptedRounds(rounds)

    def double(inner: ModelStreams) -> ModelStreams:
        del inner
        return model

    return double


async def test_the_world_answers_the_right_calls_with_the_figures_the_cases_expect(
    world: tuple[LeoBench, Seeded],
) -> None:
    bench, seeded = world

    async def played(name: str, *rounds: EvalRound) -> tuple[Trace, Verdict]:
        bench.model.double = scripted(rounds)
        outcome = await play(bench, seeded, BY_ID[name], "en")
        return outcome.trace, outcome.verdict

    trace, verdict = await played(
        "revenue_growth", query(WINDOWS), EvalRound(say="4 466 600 ₽ against 4 879 600 ₽.")
    )
    assert "4466600" in trace.read()
    assert (trace.outcome, verdict) == ("answered", Verdict())

    trace, verdict = await played(
        "revenue_growth", query(WINDOWS), EvalRound(say="4 500 123 ₽ against 4 879 600 ₽.")
    )
    assert verdict.facts == ("no number 4.4666e+06",)
    assert verdict.invented == ("4 500 123",)

    goods = EvalCall(tool="inventory.products", arguments={"query": "AirPods Pro 3"})
    trace, verdict = await played(
        "stock_one", EvalRound(calls=(goods,)), EvalRound(say="20 are left.")
    )
    assert json.loads(next(iter(trace.read().splitlines())))["goods"][0]["stock"] == 20
    assert verdict.right
    assert trace.waterfall()["total"] < 5

    assert judge(BY_ID["best_offer"], ("", "en"), trace).tools


async def test_a_supplier_reads_its_own_side(world: tuple[LeoBench, Seeded]) -> None:
    bench, seeded = world
    sql = (
        "SELECT SUM(revenue) AS revenue, SUM(margin) AS margin FROM analytics_account_daily "
        "WHERE day > current_date - 30"
    )
    bench.model.double = scripted((query(sql), EvalRound(say="3,565,500 roubles.")))
    outcome = await play(bench, seeded, BY_ID["s_revenue_30d"], "en")
    assert "158500" in outcome.trace.read()
    assert outcome.verdict.right
