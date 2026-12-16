"""A turn never ends in silence (seen in production on 2026-12-15 with "Think longer").

A reasoning model may finish its last round with no words at all. Leo then asks once more,
without reasoning and tools, with a note asking for the answer in words; the person gets that
answer. When the second reply is empty too, the run fails as when the model is unavailable,
instead of recording an empty answer the cabinet would show as nothing.
"""

import uuid

from gorbusha.core.ai.requests import ChatRequest, ReasoningEffort, TextPart
from gorbusha.core.ai.results import ChatDelta
from gorbusha.features.agent.infrastructure.prompts import EMPTY_ANSWER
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
    assert (again.reasoning, again.tools) == (None, ())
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
    assert [data["code"] for data in failed] == ["model_unavailable"]
    assert len(turn_bench.model.calls) == 2
