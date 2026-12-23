"""Compacted long turns keep the newest result, free folded reads and finish every batch."""

import json
import re
import uuid
from dataclasses import replace

import pytest

from gorbusha.core.ai.requests import ChatRequest, Role
from gorbusha.core.ai.results import ChatDelta
from gorbusha.features.agent.application.plain_messages import text_of
from gorbusha.features.agent.domain.run_compaction import request_tokens
from gorbusha.features.agent.infrastructure.prompts import CONTEXT_COMPACTED
from tests.features.agent.tool_doubles import ProbeTools, calling, saying
from tests.features.agent.turn_bench import TurnBench, stream_of


@pytest.fixture
def probe_tools() -> ProbeTools:
    """The probe with its reversible write for the batch scenario."""
    return ProbeTools(reversible=True)


def tool_texts(request: ChatRequest) -> list[str]:
    """What the model reads back from tools in a request."""
    return [text_of(message) for message in request.messages if message.role is Role.TOOL]


def request_text(request: ChatRequest) -> str:
    """All the model reads in a request."""
    return "\n".join(text_of(message) for message in request.messages)


async def limited(turn_bench: TurnBench, person: uuid.UUID, room: int) -> int:
    """Set the turn context room above its base, the way the compaction tests measure it."""
    measured = await turn_bench.thread(person)
    await turn_bench.ask(person, measured, "Measure.")
    base = request_tokens(turn_bench.model.calls[-1])
    limit = int((base + room) / 0.95) + 1
    engine = turn_bench.queue.engine
    assert engine is not None
    engine._parts = replace(engine._parts, context_tokens=limit)
    turn_bench.model.calls.clear()
    return limit


async def test_compaction_folds_old_rounds_and_keeps_the_newest_result_whole(
    turn_bench: TurnBench,
) -> None:
    person = uuid.uuid4()
    limit = await limited(turn_bench, person, 2_200)
    turn_bench.tools.fresh = True
    long_items = [f"unique-{number} " + "word " * 12 for number in range(40)]

    def big_page(request: ChatRequest) -> list[ChatDelta]:
        del request
        turn_bench.tools.items = long_items
        return calling(("tasks__search", '{"query": "page-0"}'))

    small = [
        calling(
            (
                "notes__search" if index % 2 == 0 else "tasks__search",
                json.dumps({"query": f"old-{index}"}),
            )
        )
        for index in range(30)
    ]
    turn_bench.model.scripts = [*small, big_page, saying("Finished.")]
    thread = await turn_bench.thread(person)

    events = stream_of(await turn_bench.ask(person, thread, "Read every page."))

    assert events[-1][0] == "run.completed"
    assert events[-1][2]["outcome"] == "answered"
    final = turn_bench.model.calls[-1]
    assert CONTEXT_COMPACTED in request_text(final)
    assert all(request_tokens(call) <= limit for call in turn_bench.model.calls)
    newest = [text for text in tool_texts(final) if "unique-39" in text]
    assert newest
    assert "truncated" not in newest[-1]


async def test_a_read_folded_from_the_context_can_run_again(turn_bench: TurnBench) -> None:
    person = uuid.uuid4()
    await limited(turn_bench, person, 500)
    turn_bench.tools.items = ["Important item 42"]
    turn_bench.tools.fresh = True
    repeat = ("notes__search", json.dumps({"query": "repeat-me"}))
    rounds = [
        *(
            calling(("notes__search", json.dumps({"query": f"unique-{index}"})))
            for index in range(1, 12)
        ),
    ]
    turn_bench.model.scripts = [calling(repeat), *rounds, calling(repeat), saying("Done.")]
    thread = await turn_bench.thread(person)

    events = stream_of(await turn_bench.ask(person, thread, "Read and repeat."))

    assert events[-1][0] == "run.completed"
    assert events[-1][2]["outcome"] == "answered"
    assert CONTEXT_COMPACTED in request_text(turn_bench.model.calls[12])
    assert turn_bench.tools.ran.count("repeat-me") == 2
    assert "duplicate_call" not in "\n".join(tool_texts(turn_bench.model.calls[-1]))


async def test_a_paged_result_read_can_repeat_after_compaction(turn_bench: TurnBench) -> None:
    person = uuid.uuid4()
    await limited(turn_bench, person, 500)
    turn_bench.tools.items = ["Important item 42"]
    turn_bench.tools.fresh = True
    references: list[str] = []

    def read_ref(request: ChatRequest) -> list[ChatDelta]:
        found = re.search(r"result_ref=([0-9a-f-]{36})", request_text(request))
        assert found is not None
        references.append(found.group(1))
        return calling(("core__read_result", json.dumps({"result_ref": found.group(1)})))

    def repeat_ref(request: ChatRequest) -> list[ChatDelta]:
        del request
        return calling(("core__read_result", json.dumps({"result_ref": references[-1]})))

    before = [
        calling(("notes__search", json.dumps({"query": f"before-{index}"}))) for index in range(12)
    ]
    after = [
        calling(("tasks__search", json.dumps({"query": f"after-{index}"}))) for index in range(12)
    ]
    turn_bench.model.scripts = [*before, read_ref, *after, repeat_ref, saying("Done.")]
    thread = await turn_bench.thread(person)

    events = stream_of(await turn_bench.ask(person, thread, "Read the kept page twice."))
    steps = [data["activity"] for kind, _, data in events if kind == "step.completed"]

    assert events[-1][0] == "run.completed"
    assert events[-1][2]["outcome"] == "answered"
    assert steps.count("core.read_result") == 2
    assert [kind for kind, _, _ in events if kind == "step.failed"] == []


async def test_a_long_paged_turn_finishes_every_write_batch_under_compaction(
    turn_bench: TurnBench,
) -> None:
    person = uuid.uuid4()
    await limited(turn_bench, person, 700)
    scripts = [
        piece
        for page in range(12)
        for piece in (
            calling(("tasks__search", json.dumps({"query": f"page-{page}"}))),
            calling(("tasks__move", json.dumps({"query": f"batch-{page}"}))),
        )
    ]
    turn_bench.model.scripts = [*scripts, saying("Every page is done.")]
    thread = await turn_bench.thread(person)

    events = stream_of(await turn_bench.ask(person, thread, "Read and change every page."))

    assert events[-1][0] == "run.completed"
    assert events[-1][2]["outcome"] == "answered"
    assert turn_bench.tools.ran == [f"page-{page}" for page in range(12)]
    assert len(turn_bench.tools.executed) == 12
    assert not any(
        "duplicate_call" in text for call in turn_bench.model.calls for text in tool_texts(call)
    )
