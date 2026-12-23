"""An answer that breaks, is refused or runs out of room never reaches the person as an answer.

The model may stop in the middle of a sentence because the connection broke, the provider's
filter cut it, the token limit came, or it wrote its tool call as text. Each has its own end:
asked again without the half that was shown, a named failure, or the answer carried on.
"""

import uuid

import pytest

from gorbusha.core.ai.errors import AiCallError, AiFailure
from gorbusha.core.ai.results import ChatDelta
from tests.features.agent.test_thread_care import sample
from tests.features.agent.tool_doubles import MODEL, USAGE, calling, saying
from tests.features.agent.turn_bench import TurnBench, stream_of
from tests.harness.connections import fetch_rows

SEARCH = ("notes__search", '{"query": "budget"}')
HALF = [ChatDelta(text="There are twen")]
LEAK = "<tool_call>notes__search</tool_call>"
BROKEN = AiCallError(AiFailure.PROVIDER_ERROR)


def ending(text: str, finish: str) -> list[ChatDelta]:
    """A reply that stops for the given reason."""
    return [ChatDelta(text=text), ChatDelta(finish_reason=finish, usage=USAGE, model=MODEL)]


async def asked(bench: TurnBench) -> tuple[str, str, str]:
    """One question: how the run ended, the text the person was left with, the text kept."""
    person = uuid.uuid4()
    thread = await bench.thread(person)
    bench.model.calls.clear()
    shown, ended = "", ""
    for kind, _, data in stream_of(await bench.ask(person, thread, "How many are left?")):
        if kind == "text.delta":
            shown += data["text"]
        elif kind == "text.replace":
            shown = data["text"]
        elif kind in {"run.completed", "run.failed"}:
            ended = data.get("code") or data["outcome"]
            ended += " truncated" if data.get("truncated") else ""
    [kept] = await fetch_rows(
        bench.connection,
        "SELECT text FROM agent_messages WHERE thread_id = %s AND role = 'assistant'"
        " AND tool_calls IS NULL",
        (uuid.UUID(thread),),
    )
    return ended, shown, str(kept["text"])


async def test_a_stream_that_breaks_in_a_sentence_is_asked_again(turn_bench: TurnBench) -> None:
    turn_bench.model.scripts = [HALF, saying("Twenty are left.")]
    turn_bench.model.failures = [BROKEN, None]

    ended, shown, kept = await asked(turn_bench)

    assert (ended, shown, kept) == ("answered", "Twenty are left.", "Twenty are left.")
    first, again = turn_bench.model.contexts[-2:]
    assert again.effect_key != first.effect_key, "the second call is paid under its own key"
    assert again.deadline is not None
    assert first.deadline is not None
    assert again.deadline < first.deadline, "both attempts share the round's time"


async def test_a_stream_that_breaks_while_writing_a_call_is_asked_again(
    turn_bench: TurnBench,
) -> None:
    turn_bench.model.scripts = [[ChatDelta(model=MODEL)], calling(SEARCH), saying("Twenty.")]
    turn_bench.model.failures = [BROKEN, None, None]

    assert await asked(turn_bench) == ("answered", "Twenty.", "Twenty.")
    assert turn_bench.tools.ran == ["budget"]


async def test_a_stream_that_keeps_breaking_fails_with_its_last_words(
    turn_bench: TurnBench,
) -> None:
    turn_bench.model.scripts = [HALF]
    turn_bench.model.failures = [BROKEN]

    assert await asked(turn_bench) == ("model_error", "There are twen", "There are twen")
    assert len(turn_bench.model.calls) == 2


async def test_a_reply_the_provider_s_filter_cut_is_a_refusal(turn_bench: TurnBench) -> None:
    turn_bench.model.scripts = [ending("I can tell you that", "content_filter")]

    assert await asked(turn_bench) == ("model_refused", "", "")
    assert len(turn_bench.model.calls) == 1, "nobody shops for a model that would agree"


async def test_a_call_written_as_text_is_withdrawn_and_asked_again(turn_bench: TurnBench) -> None:
    turn_bench.model.scripts = [saying(LEAK), calling(SEARCH), saying("Twenty are left.")]

    assert await asked(turn_bench) == ("answered", "Twenty are left.", "Twenty are left.")
    assert turn_bench.tools.ran == ["budget"]
    registry, _ = turn_bench.observed
    assert sample(registry, "gorbusha_agent_mended_answers_total", reason="empty") == 1


async def test_calls_written_as_text_every_time_are_no_answer(turn_bench: TurnBench) -> None:
    turn_bench.model.scripts = [saying(LEAK)]

    assert await asked(turn_bench) == ("model_empty", "", "")


@pytest.mark.parametrize(
    ("rest", "ended", "text"),
    [
        ([ending("five, six.", "stop")], "answered", "One, two, five, six."),
        (
            [ending("three, ", "length"), ending("four.", "stop")],
            "answered",
            "One, two, three, four.",
        ),
        # Продолжить нечем или модель пошла по кругу: остаётся сказанное, с пометкой об обрыве.
        ([ending("", "stop")], "answered truncated", "One, two, "),
        ([ending("One, two, ", "length")], "answered truncated", "One, two, "),
    ],
)
async def test_an_answer_that_ran_out_of_room_is_carried_on(
    turn_bench: TurnBench, rest: list[list[ChatDelta]], ended: str, text: str
) -> None:
    turn_bench.model.scripts = [ending("One, two, ", "length"), *rest]

    assert await asked(turn_bench) == (ended, text, text)
    assert len(turn_bench.model.calls) == 1 + len(rest)
    registry, _ = turn_bench.observed
    mended = sample(registry, "gorbusha_agent_mended_answers_total", reason="length")
    assert mended == len(rest)
