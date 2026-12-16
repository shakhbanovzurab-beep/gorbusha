"""A turn never ends in silence (seen in production on 2026-12-15 with "Think longer").

A reasoning model may finish its last round with no words at all. Leo then asks once more,
with minimal reasoning and no tools, with a note asking for the answer in words; the person
gets that answer. When the second reply is empty too, the run fails as `model_empty` instead
of recording an empty answer the cabinet would show as nothing.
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
from gorbusha.features.agent.application.model_round import worded_answer
from gorbusha.features.agent.application.model_stream import AnswerBuffer
from gorbusha.features.agent.infrastructure.prompts import EMPTY_ANSWER
from gorbusha.features.agent.infrastructure.turn_graph import ModelAnswer
from tests.features.agent.tool_doubles import MODEL, USAGE, saying
from tests.features.agent.turn_bench import TurnBench, stream_of

SILENT = [ChatDelta(finish_reason="stop", usage=USAGE, model=MODEL)]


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
    assert (again.reasoning, again.tools) == (ReasoningEffort.MINIMAL, ())
    assert last_words(again) == EMPTY_ANSWER
    completed = [data for kind, _, data in stream_of(answer) if kind == "run.completed"]
    assert [data["outcome"] for data in completed] == ["answered"]
    assert "Here are the charts." in answer.text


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
        "agent.turn:run:1:worded",
        "agent.turn:run:1:worded:1",
        "agent.turn:run:1:worded:2",
    ]
    for _, _, sent in asked:
        assert (sent.reasoning, sent.tools) == (ReasoningEffort.MINIMAL, ())
        assert last_words(sent) == EMPTY_ANSWER
