"""Task manager, progress monitor, isolated subagents and dynamic context limits."""

import json
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import cast

import pytest

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolResult
from gorbusha.core.ai.calls import ModelRef, ModelRoute, Provider
from gorbusha.core.ai.errors import AiCallError, AiFailure
from gorbusha.core.ai.limits import InputCaps
from gorbusha.core.ai.requests import ChatRequest, ReasoningEffort, Role
from gorbusha.core.ai.results import ChatDelta, ChatResult, Usage
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.agent.application import steps_checkpoint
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
from gorbusha.features.agent.channels.agent_delegate_tools import (
    DelegateChats,
    DelegateInput,
    delegate_tools,
)
from gorbusha.features.agent.domain.task_plan import TaskPlan
from gorbusha.features.agent.infrastructure.prompts import (
    CONCLUDE,
    PLAN_NOTE,
    PROGRESS_STALLED_NOTE,
    PROGRESS_STOP_NOTE,
)
from gorbusha.features.analytics.channels.agent_query import QUERY, QueryOut
from tests.features.agent.tool_doubles import NOTES_SEARCH, NOTES_WAIT, Found, calling, saying
from tests.features.agent.turn_bench import TurnBench, stream_of

PLAN = json.dumps(
    {
        "goal": "Sort all goods",
        "stages": [
            {"title": "Read goods", "status": "active", "detail": "catalog loaded"},
            {"title": "Assign goods", "status": "pending"},
        ],
    }
)
SEARCH = ("notes__search", '{"query": "same"}')


def all_text(request: ChatRequest) -> str:
    return "\n".join(text_of(message) for message in request.messages)


async def test_the_task_plan_is_kept_in_notes_across_segment_handovers(
    turn_bench: TurnBench, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(steps_checkpoint, "SEGMENT_SOFT", timedelta(0))
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    turn_bench.model.scripts = [
        calling(("core__load_toolset", '{"name": "coordination"}')),
        calling(("core__plan", PLAN)),
        calling(SEARCH),
        saying("Done."),
    ]

    events = stream_of(await turn_bench.ask(person, thread, "Sort goods."))
    await turn_bench.queue.settle()

    assert events[-1][0] == "run.completed"
    assert events[-1][2]["outcome"] == "answered"
    assert turn_bench.queue.continued
    second = all_text(turn_bench.model.calls[2])
    third = all_text(turn_bench.model.calls[-1])
    assert "Task plan from Gorbusha" in second
    assert "1. [active] Read goods — catalog loaded" in second
    assert "2. [pending] Assign goods" in second
    assert "Task plan from Gorbusha" in third
    assert PLAN_NOTE.split("{plan}")[0] in third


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


class FakeChat:
    """A provider double collecting the isolated subagent request."""

    def __init__(self) -> None:
        self.calls: list[tuple[object, ModelRoute, ChatRequest]] = []

    async def chat(self, context: object, route: ModelRoute, request: ChatRequest) -> ChatResult:
        self.calls.append((context, route, request))
        return ChatResult(
            text='{"labels":["phones","cases"]}',
            tool_calls=(),
            finish_reason="stop",
            model=route.primary,
            usage=Usage(input_tokens=10, output_tokens=4),
        )


async def test_a_subagent_runs_in_an_isolated_context_and_returns_structured_data() -> None:
    chat = FakeChat()
    route = ModelRoute(ModelRef(Provider.OPENROUTER, "probe/subagent"))

    async def consent(context: ToolContext) -> bool:
        del context
        return True

    tool = next(
        item
        for item in delegate_tools(cast("DelegateChats", chat), lambda: route, consent)
        if item.spec.name == "core.delegate"
    )
    assert isinstance(tool, ReadTool)
    person = uuid.uuid4()
    context = ToolContext(
        TenancyScope(person), uuid.uuid4(), datetime.now(UTC) + timedelta(seconds=30)
    )

    result = await tool.run(
        DelegateInput(task="Label the list", context="phone\ncase", keys=["labels"]), context
    )

    assert result.output is not None
    assert result.output.data == {"labels": ["phones", "cases"]}
    assert len(chat.calls) == 1
    _call, used_route, request = chat.calls[0]
    assert used_route == route
    assert request.reasoning is ReasoningEffort.NONE
    assert len(request.messages) == 2
    user_text = text_of(request.messages[1])
    assert "Label the list" in user_text
    assert "phone\ncase" in user_text
    assert "tools" not in user_text


def test_progress_counts_only_new_reads_plans_and_successful_rounds() -> None:
    state = ProgressState()
    assert state.note_read("read-1") is True
    assert state.progress_count == 1
    assert state.note_read("read-1") is False
    assert state.finish_round(1) is False
    assert state.stalled_rounds == 1
    assert state.note_read("read-2") is True
    assert state.stalled_rounds == 0
    plan = TaskPlan.from_dict(
        {"goal": "Sort goods", "stages": [{"title": "Read goods", "status": "active"}]}
    )
    assert state.update_plan(plan) is True
    before = state.progress_count
    assert state.update_plan(plan) is False
    assert state.progress_count == before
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
