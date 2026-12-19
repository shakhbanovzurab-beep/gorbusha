"""A turn never ends in silence (seen in production on 2026-12-15 with "Think longer").

A reasoning model may spend its whole output limit on hidden reasoning and finish a round with
no words. Leo asks once more with reasoning disabled and the round's tools kept, with a note to
continue the task; the person gets the action or the answer. The retry also moves to the route's
fallback and configured standard models when the model keeps answering empty or leaks tool-call
markup. When every reply is empty, the run fails as `model_empty` instead of recording silence.
"""

import uuid

from gorbusha.core.ai.calls import (
    CallClass,
    CallContext,
    CallOrigin,
    ModelRef,
    ModelRoute,
    PlatformAccount,
    Provider,
)
from gorbusha.core.ai.requests import ChatMessage, ChatRequest, ReasoningEffort, Role, TextPart
from gorbusha.core.ai.results import ChatDelta
from gorbusha.features.agent.application.model_round import with_backup, worded_answer
from gorbusha.features.agent.application.model_stream import AnswerBuffer
from gorbusha.features.agent.infrastructure.prompts import EMPTY_ANSWER
from gorbusha.features.agent.infrastructure.turn_graph import ModelAnswer
from tests.features.agent.tool_doubles import MODEL, USAGE, calling, saying
from tests.features.agent.turn_bench import TurnBench, stream_of

SILENT = [ChatDelta(finish_reason="stop", usage=USAGE, model=MODEL)]
SEARCH = ("notes__search", '{"query": "budget"}')


def last_words(call: ChatRequest) -> str:
    """The text of the last message a model call received."""
    return "".join(part.text for part in call.messages[-1].parts if isinstance(part, TextPart))


async def test_an_empty_answer_is_asked_for_again_in_words(turn_bench: TurnBench) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    turn_bench.model.scripts = [SILENT, saying("Here are the charts.")]

    answer = await turn_bench.ask(person, thread, "Build the charts.", think_longer=True)

    first, again = turn_bench.model.calls
    assert first.reasoning is ReasoningEffort.HIGH
    assert again.reasoning is ReasoningEffort.NONE
    assert again.tools == first.tools
    assert last_words(again) == EMPTY_ANSWER
    completed = [data for kind, _, data in stream_of(answer) if kind == "run.completed"]
    assert [data["outcome"] for data in completed] == ["answered"]
    assert "Here are the charts." in answer.text


async def test_an_empty_answer_retries_with_its_tools_to_continue_the_task(
    turn_bench: TurnBench,
) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    turn_bench.model.scripts = [SILENT, calling(SEARCH), saying("Done.")]

    answer = await turn_bench.ask(person, thread, "Look it up.")

    first, again, after = turn_bench.model.calls
    assert first.reasoning is ReasoningEffort.NONE
    assert (again.reasoning, again.tools) == (ReasoningEffort.NONE, first.tools)
    assert last_words(again) == EMPTY_ANSWER
    assert after.reasoning is ReasoningEffort.NONE
    assert turn_bench.tools.ran == ["budget"]
    assert "Done." in answer.text


async def test_a_second_empty_answer_fails_the_turn(turn_bench: TurnBench) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    turn_bench.model.scripts = [SILENT, SILENT]

    answer = await turn_bench.ask(person, thread, "Build the charts.")

    failed = [data for kind, _, data in stream_of(answer) if kind == "run.failed"]
    assert [data["code"] for data in failed] == ["model_empty"]
    assert len(turn_bench.model.calls) == 2


async def test_an_empty_answer_tries_the_route_s_fallback_and_standard_models() -> None:
    primary = ModelRef(Provider.OPENROUTER, "probe/primary")
    fallback = ModelRef(Provider.OPENROUTER, "probe/fallback")
    standard = ModelRef(Provider.OPENROUTER, "probe/standard")
    route = ModelRoute(primary, (fallback,), standard)
    asked: list[tuple[str, str, ChatRequest]] = []

    async def stream_once(
        context: CallContext, candidate: ModelRoute, request: ChatRequest
    ) -> ModelAnswer:
        asked.append((context.effect_key, candidate.primary.model, request))
        text = "From the standard." if candidate.primary == standard else ""
        return ModelAnswer(text, "stop", None, 1, candidate.primary.model)

    async def write(_text: str) -> None:
        return None

    context = CallContext(
        effect_key="agent.turn:run:1",
        feature="agent.turn",
        call_class=CallClass.STANDARD,
        origin=CallOrigin.INTERACTIVE,
        platform_account=PlatformAccount.SYSTEM,
    )
    request = ChatRequest(
        messages=(ChatMessage(Role.USER, (TextPart("Hello"),)),), max_output_tokens=100
    )
    answer = await worded_answer(AnswerBuffer(write, 0.0), stream_once, context, route, request)

    assert answer.text == "From the standard."
    assert [model for _, model, _ in asked] == ["probe/primary", "probe/fallback", "probe/standard"]
    assert [key for key, _, _ in asked] == [
        "agent.turn:run:1:empty",
        "agent.turn:run:1:empty:1",
        "agent.turn:run:1:empty:2",
    ]
    for _, _, sent in asked:
        assert (sent.reasoning, sent.tools) == (ReasoningEffort.NONE, ())
        assert last_words(sent) == EMPTY_ANSWER


async def test_leaked_tool_markup_is_not_an_answer_and_falls_back_to_the_standard_model() -> None:
    primary = ModelRef(Provider.OPENROUTER, "probe/primary")
    backup = ModelRef(Provider.OPENROUTER, "probe/backup")
    route = ModelRoute(primary)
    asked: list[str] = []

    async def stream_once(
        context: CallContext, candidate: ModelRoute, request: ChatRequest
    ) -> ModelAnswer:
        del context, request
        asked.append(candidate.primary.model)
        text = "<｜DSML｜ calls>...</｜DSML｜ calls>" if candidate.primary == primary else "Words."
        return ModelAnswer(text, "stop", None, 1, candidate.primary.model)

    async def write(_text: str) -> None:
        return None

    context = CallContext(
        effect_key="agent.turn:run:1",
        feature="agent.turn",
        call_class=CallClass.STANDARD,
        origin=CallOrigin.INTERACTIVE,
        platform_account=PlatformAccount.SYSTEM,
    )
    request = ChatRequest(
        messages=(ChatMessage(Role.USER, (TextPart("Hello"),)),), max_output_tokens=100
    )
    answer = await worded_answer(
        AnswerBuffer(write, 0.0),
        stream_once,
        context,
        with_backup(route, ModelRoute(backup)),
        request,
    )

    assert answer.text == "Words."
    assert asked == ["probe/primary", "probe/backup"]
