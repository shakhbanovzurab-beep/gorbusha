"""The progress monitor and the context limits of each model."""

import json
import uuid
from types import SimpleNamespace
from typing import cast

import pytest

from gorbusha.core.agent_tools.results import ToolResult
from gorbusha.core.ai.calls import ModelRef, ModelRoute, Provider
from gorbusha.core.ai.errors import AiCallError, AiFailure
from gorbusha.core.ai.limits import InputCaps
from gorbusha.core.ai.requests import ChatRequest, Role
from gorbusha.core.ai.results import ChatDelta
from gorbusha.features.agent.application.run_context import (
    text_message,
    text_of,
)
from gorbusha.features.agent.application.run_engine_parts import EngineParts
from gorbusha.features.agent.application.run_progress_state import (
    STALL_STOP,
    ProgressState,
    read_progress_key,
)
from gorbusha.features.agent.application.steps_model_fit import context_limit
from gorbusha.features.agent.infrastructure.prompts import (
    CONCLUDE,
    PROGRESS_STALLED_NOTE,
    PROGRESS_STOP_NOTE,
)
from gorbusha.features.analytics.channels.agent_query import QUERY, QueryOut
from tests.features.agent.tool_doubles import NOTES_SEARCH, NOTES_WAIT, Found, calling, saying
from tests.features.agent.turn_bench import TurnBench, stream_of

SEARCH = ("notes__search", '{"query": "same"}')


def all_text(request: ChatRequest) -> str:
    return "\n".join(text_of(message) for message in request.messages)


async def test_repeated_useless_rounds_prompt_a_strategy_change_and_stop(
    turn_bench: TurnBench,
) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    repeats: list[int] = []

    def stubborn(request: ChatRequest) -> list[ChatDelta]:
        repeats.append(len(request.tools))
        if not request.tools:
            return saying("Stopped because the turn made no progress.")
        return calling(SEARCH)

    turn_bench.model.scripts = [stubborn]
    events = stream_of(await turn_bench.ask(person, thread, "Try forever."))

    assert events[-1][0] == "run.completed"
    assert events[-1][2]["outcome"] == "answered"
    assert len(turn_bench.model.calls) == STALL_STOP + 2
    texts = [all_text(call) for call in turn_bench.model.calls]
    assert any("no new data or changes were made" in text for text in texts)
    assert any(PROGRESS_STALLED_NOTE.split("{rounds}")[0] in text for text in texts)
    assert PROGRESS_STOP_NOTE.split("{rounds}")[0] in texts[-1]
    assert turn_bench.model.calls[-1].tools == ()
    assert repeats[-1] == 0


def test_progress_counts_only_new_reads_until_the_task_is_verified() -> None:
    state = ProgressState()
    assert state.note_read("read-1") is True
    assert state.progress_count == 1
    assert state.note_read("read-1") is False
    assert state.finish_round(1) is False
    assert state.stalled_rounds == 1
    assert state.note_read("read-2") is True
    assert state.stalled_rounds == 0
    assert state.mark_completed("probe.write", progressed=False) is True
    before_completed = state.progress_count
    assert state.note_read("read-3") is False
    assert state.finish_round(before_completed) is False
    assert state.stalled_rounds == 1
    assert state.completed_by == "probe.write"


def test_a_read_error_and_a_repeated_result_do_not_reset_the_stall() -> None:
    state = ProgressState()
    data = ToolResult(
        QueryOut(
            columns=["n"], rows=[{"n": 0}], row_count=1, truncated=False,
            duration_ms=1, error=None, chart_error=None,
        ),
        progress_key="result-1",
    )  # fmt: skip
    failed = ToolResult(
        QueryOut(
            columns=[], rows=[], row_count=0, truncated=False,
            duration_ms=1, error="unknown_column", chart_error=None,
        )
    )  # fmt: skip

    assert read_progress_key(QUERY, data) == "result-1"
    assert state.note_read("result-1") is True
    assert state.note_read("result-1") is False
    assert read_progress_key(QUERY, failed) is None


def test_a_read_is_told_by_its_data_not_by_its_words() -> None:
    empty, again = ToolResult(Found(items=[])), ToolResult(Found(items=[]))
    other = ToolResult(Found(items=["Budget review"]))

    assert read_progress_key(NOTES_SEARCH, empty) == read_progress_key(NOTES_SEARCH, again)
    assert read_progress_key(NOTES_SEARCH, empty) != read_progress_key(NOTES_SEARCH, other)
    assert read_progress_key(NOTES_SEARCH, empty) != read_progress_key(NOTES_WAIT, empty)


async def test_other_words_that_find_nothing_new_end_in_an_answer(turn_bench: TurnBench) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    turn_bench.tools.items = []

    def searching(request: ChatRequest) -> list[ChatDelta]:
        if not request.tools:
            return saying("Nothing was found.")
        return calling(("notes__search", json.dumps({"query": f"w{len(request.messages)}"})))

    turn_bench.model.scripts = [searching]
    events = stream_of(await turn_bench.ask(person, thread, "Find the letter."))
    last = all_text(turn_bench.model.calls[-1])

    assert events[-1][2]["outcome"] == "answered"
    # Первый поиск — данные, дальше STALL_STOP раундов без нового, затем ответ.
    assert len(turn_bench.model.calls) == STALL_STOP + 2
    assert PROGRESS_STOP_NOTE.format(rounds=STALL_STOP) in last
    # Просьба дозапросить не спорит с просьбой закончить.
    assert CONCLUDE.split("{rounds}")[1] not in last


def test_context_limits_are_chosen_per_model_route() -> None:
    route = ModelRoute(ModelRef(Provider.OPENROUTER, "deepseek/model"))
    parts = cast(
        "EngineParts",
        SimpleNamespace(
            context_tokens=32_000,
            model_context_tokens={"deepseek/model": 128_000},
        ),
    )
    assert context_limit(parts, route) == 128_000
    unknown = ModelRoute(ModelRef(Provider.OPENROUTER, "other/model"))
    assert context_limit(parts, unknown) == 32_000


def test_input_caps_allow_a_wider_configured_model_and_keep_the_default_cap() -> None:
    request = ChatRequest(
        messages=(text_message(Role.USER, "x" * 160_000),),
        max_output_tokens=100,
    )
    caps = InputCaps(
        context_tokens=32_000,
        images=6,
        image_bytes=8 * 1024 * 1024,
        model_context_tokens={"deepseek/model": 128_000},
    )
    caps.check_chat(request, ["deepseek/model"])
    with pytest.raises(AiCallError) as raised:
        caps.check_chat(request, ["other/model"])
    assert raised.value.failure is AiFailure.INPUT_TOO_LARGE
