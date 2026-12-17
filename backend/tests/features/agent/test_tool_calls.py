"""Calls that do not run, calls that fail, the cabinet's action and the rounds' end (step 6)."""

import json
import uuid
from typing import Any

from gorbusha.core.ai.errors import AiCallError, AiFailure
from gorbusha.core.ai.requests import ChatRequest, Role
from gorbusha.core.ai.results import ChatDelta
from gorbusha.features.agent.application.run_context import text_of
from gorbusha.features.agent.domain.budgets import HARD_ROUNDS, SOFT_ROUNDS
from gorbusha.features.agent.infrastructure.prompts import (
    CONCLUDE,
    LAST_ROUND,
    REPEATED_READS,
    REPEATED_TOOL_STOP,
)
from tests.features.agent.tool_doubles import calling, saying
from tests.features.agent.turn_bench import TurnBench, stream_of
from tests.features.agent.turn_doubles import Script
from tests.harness.connections import fetch_rows

SEARCH = ("notes__search", '{"query": "budget"}')


def answers(request: ChatRequest) -> list[Any]:
    """What the model read back for each call of its last round, unwrapped."""
    read = []
    for message in request.messages:
        if message.role is Role.TOOL:
            text = text_of(message)
            if text.startswith("<<untrusted"):
                text = "\n".join(text.split("\n")[1:-1])
            read.append(json.loads(text))
    return read


def codes(request: ChatRequest) -> list[str | None]:
    """The error code of each answer, None for a result."""
    return [answer.get("error", {}).get("code") for answer in answers(request)]


async def asked(turn_bench: TurnBench, *rounds: list[ChatDelta]) -> list[Any]:
    """A turn whose model plays the rounds, then answers: its stream."""
    turn_bench.model.scripts = [*rounds, saying("Done.")]
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    return stream_of(await turn_bench.ask(person, thread, "Look it up."))


async def test_a_call_that_cannot_run_is_answered_with_an_error_and_never_runs(
    turn_bench: TurnBench,
) -> None:
    events = await asked(
        turn_bench,
        calling(
            ("mail__send", "{}"),
            ("notes__search", '{"q": 1}'),
            ("core__load_toolset", '{"name": "mail"}'),
            ("tasks__delete", '{"query": "x"}'),
            SEARCH,
        ),
    )
    read = answers(turn_bench.model.calls[1])

    assert codes(turn_bench.model.calls[1]) == [
        "unknown_tool", "invalid_arguments", "invalid_arguments", "unknown_tool", None,
    ]  # fmt: skip
    assert set(read[1]["error"]["fields"].split(", ")) == {"q", "query"}
    assert read[2]["error"]["fields"] == "name"
    assert turn_bench.tools.ran == ["budget"]
    assert [data["activity"] for kind, _, data in events if kind == "step.started"] == [
        "notes.search"
    ]
    assert events[-1][0] == "run.completed"


async def test_a_round_runs_eight_calls_and_refuses_the_cut_one(turn_bench: TurnBench) -> None:
    nine = calling(*[("notes__search", json.dumps({"query": f"q{n}"})) for n in range(9)])
    cut = calling(SEARCH, ("notes__search", '{"query": "bud'), finish="length")

    await asked(turn_bench, nine, cut)

    assert codes(turn_bench.model.calls[1]) == [None] * 8 + ["too_many_calls"]
    assert codes(turn_bench.model.calls[2])[9:] == [None, "cut_call"]
    assert sorted(turn_bench.tools.ran) == sorted([f"q{n}" for n in range(8)] + ["budget"])


async def test_an_identical_tool_call_is_refused_instead_of_running_twice(
    turn_bench: TurnBench,
) -> None:
    await asked(turn_bench, calling(SEARCH), calling(SEARCH))

    assert turn_bench.tools.ran == ["budget"]
    assert "duplicate_call" in codes(turn_bench.model.calls[2])
    assert "duplicate_call" in text_of(turn_bench.model.calls[2].messages[-1])


async def test_a_tool_that_fails_twice_in_a_row_is_not_called_again(
    turn_bench: TurnBench,
) -> None:
    events = await asked(
        turn_bench,
        calling(("notes__fail", '{"query": "a"}')),
        calling(("notes__fail", '{"query": "b"}')),
        calling(("notes__fail", '{"query": "c"}')),
    )
    failed = [data for kind, _, data in events if kind == "step.failed"]

    assert len(failed) == 2
    assert codes(turn_bench.model.calls[3]) == ["failed", "failed", "tool_failed_repeatedly"]
    assert "will not be called again" in text_of(turn_bench.model.calls[3].messages[-1])


async def test_a_read_tool_repeated_with_new_arguments_warns_then_stops(
    turn_bench: TurnBench,
) -> None:
    first = calling(*[("notes__search", json.dumps({"query": f"first-{n}"})) for n in range(8)])
    second = calling(*[("notes__search", json.dumps({"query": f"second-{n}"})) for n in range(8)])
    events = await asked(turn_bench, first, second)

    assert len(turn_bench.tools.ran) == 10
    assert text_of(turn_bench.model.calls[1].messages[-1]) == REPEATED_READS.format(
        tool="notes.search"
    )
    assert codes(turn_bench.model.calls[2]) == [None] * 10 + [
        "tool_repeatedly_called"
    ] * 6  # fmt: skip
    assert turn_bench.model.calls[2].tools == ()
    assert text_of(turn_bench.model.calls[2].messages[-1]) == REPEATED_TOOL_STOP
    assert events[-1][0] == "run.completed"


async def test_a_transient_stream_failure_retries_without_repeating_the_tool(
    turn_bench: TurnBench,
) -> None:
    turn_bench.model.scripts = [calling(SEARCH), [], saying("Recovered.")]
    turn_bench.model.failures = [
        None,
        AiCallError(AiFailure.PROVIDER_ERROR, retryable=True),
        None,
    ]
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)

    events = stream_of(await turn_bench.ask(person, thread, "Look it up."))

    assert turn_bench.tools.ran == ["budget"]
    assert len(turn_bench.model.calls) == 3
    assert events[-1][0:3:2] == (
        "run.completed",
        {"message_id": events[0][2]["reply_id"], "outcome": "answered", "truncated": False},
    )


async def test_a_slow_or_broken_tool_is_an_error_the_model_explains(
    turn_bench: TurnBench,
) -> None:
    events = await asked(
        turn_bench, calling(("notes__wait", '{"query": "a"}'), ("notes__fail", '{"query": "b"}'))
    )
    failed = {data["activity"]: data for kind, _, data in events if kind == "step.failed"}

    assert codes(turn_bench.model.calls[1]) == ["timeout", "failed"]
    assert failed["notes.wait"]["code"] == "timeout"
    assert failed["notes.fail"]["code"] == "failed"
    assert {"id", "seq", "activity", "duration_ms", "code"} <= set(failed["notes.fail"])
    assert events[-1][0] == "run.completed"


async def test_navigate_sends_the_cabinet_a_page_and_refuses_anything_else(
    turn_bench: TurnBench,
) -> None:
    events = await asked(
        turn_bench,
        calling(("core__navigate", '{"to": "/app/kanban?view=board"}')),
        calling(("core__navigate", '{"to": "https://example.com/app"}')),
        # Страницы бэклога нет: модель её выдумала (отчёт владельца 2026-10-28).
        calling(("core__navigate", '{"to": "/app/tasks"}')),
    )
    refused = json.loads(text_of(turn_bench.model.calls[3].messages[-1]))

    assert [data for kind, _, data in events if kind == "client.action"] == [
        {"navigate": {"to": "/app/kanban?view=board"}}
    ]
    assert codes(turn_bench.model.calls[3]) == [None, "invalid_arguments", "not_found"]
    assert "/app/kanban (Kanban boards with all of the user's tasks)" in refused["error"]["pages"]


async def test_the_model_is_asked_to_conclude_from_the_fifth_and_the_hard_limit_has_no_tools(
    turn_bench: TurnBench,
) -> None:
    rounds: list[Script] = [calling(SEARCH) for _ in range(HARD_ROUNDS - 1)]
    turn_bench.model.scripts = [*rounds, [ChatDelta(text="Enough."), *calling(SEARCH)]]
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)

    events = stream_of(await turn_bench.ask(person, thread, "Look it up."))
    calls = turn_bench.model.calls
    run = await fetch_rows(
        turn_bench.connection,
        "SELECT rounds, tool_calls FROM agent_runs WHERE id = %s",
        (uuid.UUID(events[0][2]["run_id"]),),
    )

    assert len(calls) == HARD_ROUNDS
    assert [text_of(call.messages[-1]) == CONCLUDE for call in calls[:-1]] == (
        [False] * SOFT_ROUNDS + [True] * (HARD_ROUNDS - 1 - SOFT_ROUNDS)
    )
    assert (text_of(calls[-1].messages[-1]), calls[-1].tools) == (LAST_ROUND, ())
    assert all(call.tools for call in calls[:-1])
    assert (run[0]["rounds"], run[0]["tool_calls"]) == (HARD_ROUNDS, HARD_ROUNDS - 1)
    assert (events[-1][0], events[-1][2]["outcome"]) == ("run.completed", "answered")
