"""Deterministic eval regressions: dropped preambles, kept answers, judge context and recovery."""

from datetime import UTC, datetime

from gorbusha.features.agent.application.eval_judge import known_before, tool_results
from gorbusha.features.agent.application.eval_observe import answer_of, preamble_of
from gorbusha.features.agent.application.eval_runner import EvalRunner
from gorbusha.features.agent.application.eval_suites import scripted_trajectory
from gorbusha.features.agent.domain.eval_cases import EvalCall, EvalExpectation, EvalRound
from gorbusha.features.agent.domain.eval_checks import (
    Observed,
    ToolRun,
    preamble_problems,
)
from gorbusha.features.agent.domain.stream import EventKind, StreamEvent
from gorbusha.features.agent.infrastructure.eval_files import load_scenarios


def test_a_dropped_preamble_is_seen_and_a_saved_mismatch_is_reported() -> None:
    events = [
        StreamEvent(1, EventKind.TEXT_DELTA, {"text": "Checking... "}),
        StreamEvent(2, EventKind.TEXT_REPLACE, {"text": ""}),
        StreamEvent(3, EventKind.TEXT_DELTA, {"text": "Done."}),
    ]
    observed = Observed(
        attempted=(),
        runs=(),
        events=(),
        outcome="answered",
        answer=answer_of(events),
        sources=0,
        navigations=(),
        calls=(),
        preamble=preamble_of(events),
        saved_answer="Done. ",
    )

    assert observed.answer == "Done."
    assert observed.preamble == "Checking... "
    assert preamble_problems(observed) == [
        "preamble before tools: 'Checking... '",
        "saved answer differs from the stream",
    ]


def test_the_judge_sees_tool_errors_and_the_meeting_date() -> None:
    scenario = next(item for item in load_scenarios() if item.id == "meeting_page")
    observed = Observed(
        attempted=(),
        runs=(
            ToolRun("notes.list_findings", "read", {}, 0),
            ToolRun("notes.search", "read", {}, 0),
        ),
        events=(),
        outcome="answered",
        answer="",
        sources=0,
        navigations=(),
        calls=(),
    )

    results = tool_results(scenario, observed)
    known = known_before(scenario, datetime(2026, 10, 20, 9, 0, tzinfo=UTC))

    assert "notes.list_findings:" in results
    assert 'notes.search: {"error":{"code":"not_found"}}' in results
    assert "2026-10-20" in known


async def test_a_failed_tool_call_is_answered_and_the_scenario_recovers(
    eval_runner: EvalRunner,
) -> None:
    base = next(scenario for scenario in load_scenarios() if scenario.id == "plan_minutes")
    recovery = base.model_copy(
        update={
            "id": "tool_error_recovery",
            "summary": "A tool error is returned to the model, which recovers with another tool.",
            "script": (
                EvalRound(calls=(EvalCall(tool="notes.search", arguments={"query": "lost"}),)),
                *base.script,
            ),
            "expect": EvalExpectation(
                calls=("notes.search", "account.get_plan"), mentions=("750",)
            ),
        }
    )

    outcome = await scripted_trajectory(eval_runner, recovery)

    assert outcome.problems == ()
