"""Context compaction inside a long turn: progress survives and the run reaches its answer."""

import json
import re
import uuid
from dataclasses import replace
from datetime import timedelta

import pytest

from gorbusha.core.agent_tools.provenance import Provenance
from gorbusha.core.ai.errors import AiCallError, AiFailure
from gorbusha.core.ai.requests import ChatRequest
from gorbusha.core.ai.results import ChatDelta
from gorbusha.features.agent.application import steps_checkpoint
from gorbusha.features.agent.application.plain_messages import text_of
from gorbusha.features.agent.application.run_progress_note import (
    CALL,
    ProgressEntry,
    build_progress_note,
)
from gorbusha.features.agent.domain.budgets import estimate_tokens
from gorbusha.features.agent.domain.run_compaction import (
    ParsedResult,
    parse_result,
    request_tokens,
    result_excerpt,
)
from gorbusha.features.agent.domain.wrapper import Label, boundary, wrap
from gorbusha.features.agent.infrastructure.prompts import CONTEXT_COMPACTED
from tests.features.agent.tool_doubles import calling, saying
from tests.features.agent.turn_bench import TurnBench, stream_of
from tests.harness.connections import fetch_rows


def test_a_result_excerpt_keeps_its_wrapper_and_ref() -> None:
    payload = Wrap(
        {"items": [f"item {n} " + "word " * 40 for n in range(20)], "result_ref": "ref-1"}
    )
    parsed = parse_result(payload.wrapped)
    excerpt = result_excerpt(parsed, 120)

    assert parsed.ref == "ref-1"
    assert excerpt.startswith(parsed.opening or "")
    assert excerpt.endswith(parsed.closing or "")
    assert excerpt.count("\n") >= 2
    assert len(excerpt) < len(parsed.content)


def test_a_progress_note_keeps_the_newest_entries_within_budget() -> None:
    entries = tuple(
        ProgressEntry(
            CALL,
            tool=f"tool.{n}",
            arguments='{"q":"' + "x" * 40 + '"}',
            outcome="done",
            reference=f"00000000-0000-0000-0000-{n:012x}",
            excerpt="wrapped excerpt",
        )
        for n in range(1, 30)
    )
    note = build_progress_note(entries, 500)

    assert note is not None
    assert note.startswith(CONTEXT_COMPACTED)
    assert "tool.29" in note
    assert "omitted" in note
    assert note.count("result_ref=") < len(entries)
    assert build_progress_note(entries, estimate_tokens(CONTEXT_COMPACTED) + 1) is None


class Wrap:
    """A wrapped result with an existing digest-shaped payload."""

    def __init__(self, value: dict[str, object]) -> None:
        self.value = value

    @property
    def wrapped(self) -> str:
        token = boundary(bytes.fromhex("00" * 12))
        return wrap(json.dumps(self.value), Label.of(Provenance.MEETING_SPEECH), token)


async def test_a_long_tool_turn_compacts_old_rounds_and_keeps_full_results(
    turn_bench: TurnBench,
) -> None:
    person = uuid.uuid4()
    measured = await turn_bench.thread(person)
    await turn_bench.ask(person, measured, "Measure.")
    base = request_tokens(turn_bench.model.calls[-1])
    limit = int((base + 500) / 0.95) + 1
    engine = turn_bench.queue.engine
    assert engine is not None
    engine._parts = replace(engine._parts, context_tokens=limit)
    turn_bench.model.calls.clear()
    turn_bench.tools.items = ["Important item 42"]
    turn_bench.tools.fresh = True
    thread = await turn_bench.thread(person)
    rounds = [
        calling(
            (
                "notes__search" if index % 2 == 0 else "tasks__search",
                json.dumps({"query": f"q-{index}"}),
            )
        )
        for index in range(12)
    ]

    def reading_ref(request: ChatRequest) -> list[ChatDelta]:
        text = "\n".join(text_of(message) for message in request.messages)
        found = re.search(r"result_ref=([0-9a-f-]{36})", text)
        assert found is not None
        return calling(("core__read_result", json.dumps({"result_ref": found.group(1)})))

    turn_bench.model.scripts = [*rounds, reading_ref, saying("Finished.")]

    events = stream_of(await turn_bench.ask(person, thread, "Complete the long task."))

    assert events[-1][0] == "run.completed"
    assert events[-1][2]["outcome"] == "answered"
    over = [
        (index, request_tokens(call))
        for index, call in enumerate(turn_bench.model.calls)
        if request_tokens(call) > limit
    ]
    assert not over, (over, limit)
    compacted_text = "\n".join(text_of(message) for message in turn_bench.model.calls[12].messages)
    assert "earlier steps of this turn were compressed" in compacted_text
    refs = re.findall(r"result_ref=([0-9a-f-]{36})", compacted_text)
    assert refs
    stored = await fetch_rows(
        turn_bench.connection,
        "SELECT payload FROM agent_tool_results WHERE user_id = %s",
        (person,),
    )
    assert any("Important item 42" in json.dumps(row["payload"]) for row in stored)
    read_back = [
        text_of(message)
        for message in turn_bench.model.calls[-1].messages
        if message.role.value == "tool"
    ]
    assert any(
        '"tool":"notes.search"' in text or '"tool":"tasks.search"' in text for text in read_back
    )
    steps = [data["activity"] for kind, _, data in events if kind == "step.completed"]
    assert "core.read_result" in steps


async def test_a_context_overflow_retries_under_a_compressed_request(
    turn_bench: TurnBench,
) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    turn_bench.tools.items = ["Long result " + "data " * 80]
    rounds = [
        calling(
            (
                "notes__search" if index % 2 == 0 else "tasks__search",
                json.dumps({"query": f"o-{index}"}),
            )
        )
        for index in range(6)
    ]
    turn_bench.model.scripts = [*rounds, [], saying("Recovered.")]
    turn_bench.model.failures = [
        *([None] * 6),
        AiCallError(AiFailure.CONTEXT_LENGTH_EXCEEDED),
        None,
    ]

    events = stream_of(await turn_bench.ask(person, thread, "Finish the long task."))

    assert events[-1][0] == "run.completed"
    assert events[-1][2]["outcome"] == "answered"
    calls = turn_bench.model.calls
    assert len(calls) == 8
    assert request_tokens(calls[7]) < request_tokens(calls[6])
    assert "earlier steps of this turn were compressed" in "\n".join(
        text_of(message) for message in calls[7].messages
    )
    assert turn_bench.model.contexts[7].effect_key.endswith(":compact1")


async def test_compaction_survives_segment_handoffs_without_duplicate_results(
    turn_bench: TurnBench, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(steps_checkpoint, "SEGMENT_SOFT", timedelta(0))
    person = uuid.uuid4()
    measured = await turn_bench.thread(person)
    await turn_bench.ask(person, measured, "Measure.")
    base = request_tokens(turn_bench.model.calls[-1])
    limit = int((base + 500) / 0.95) + 1
    engine = turn_bench.queue.engine
    assert engine is not None
    engine._parts = replace(engine._parts, context_tokens=limit)
    turn_bench.model.calls.clear()
    turn_bench.tools.items = ["Persisted item 7"]
    turn_bench.tools.fresh = True
    thread = await turn_bench.thread(person)
    rounds = [
        calling(
            (
                "notes__search" if index % 2 == 0 else "tasks__search",
                json.dumps({"query": f"s-{index}"}),
            )
        )
        for index in range(12)
    ]
    turn_bench.model.scripts = [*rounds, saying("Across segments.")]

    events = stream_of(await turn_bench.ask(person, thread, "Continue across segments."))

    assert events[-1][0] == "run.completed"
    assert events[-1][2]["outcome"] == "answered"
    assert turn_bench.queue.continued
    assert all(request_tokens(call) <= limit for call in turn_bench.model.calls)
    stored = await fetch_rows(
        turn_bench.connection,
        "SELECT id FROM agent_tool_results WHERE user_id = %s",
        (person,),
    )
    assert 0 < len(stored) <= 12
    last_text = "\n".join(text_of(message) for message in turn_bench.model.calls[-1].messages)
    assert "earlier steps of this turn were compressed" in last_text


def test_parse_result_reads_errors_without_a_reference() -> None:
    parsed: ParsedResult = parse_result('{"error":{"code":"not_found","message":"none"}}')

    assert parsed.error == "not_found"
    assert parsed.ref is None
