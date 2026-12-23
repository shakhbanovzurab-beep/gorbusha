"""What a long conversation still knows after its old turns are folded into the summary."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from gorbusha.features.agent.application.after_turn import ThreadTask
from gorbusha.features.agent.domain.budgets import SEGMENT_CAPS, Segment, estimate_tokens
from tests.features.agent.test_context import text_of
from tests.features.agent.test_thread_care import care, thread_row
from tests.features.agent.turn_bench import TurnBench
from tests.features.agent.turn_doubles import Utility

LONG = "слово " * 700
TABLE = "Итого по товарам\n" + "\n".join(f"| Товар {n} | {n} 000 ₽ |" for n in range(400))
START = datetime(2026, 12, 1, 9, tzinfo=UTC)


async def told(
    bench: TurnBench, person: uuid.UUID, thread: str, lines: list[tuple[str, str]]
) -> None:
    """The conversation so far, written straight into the thread; a server line is a card's
    decision."""
    await bench.connection.execute(
        "UPDATE agent_threads SET created_at = %s WHERE id = %s", (START, uuid.UUID(thread))
    )
    for index, (role, text) in enumerate(lines):
        note = '{"text": ' + f'"{text}"' + "}" if role == "server" else None
        await bench.connection.execute(
            "INSERT INTO agent_messages (id, created_at, thread_id, user_id, role, text, tokens,"
            " digest, status) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                uuid.uuid4(), START + timedelta(minutes=index), uuid.UUID(thread), person, role,
                "" if role == "server" else text,
                0 if role == "server" else estimate_tokens(text), note,
                "done" if role == "assistant" else None,
            ),
        )  # fmt: skip


async def folded(
    bench: TurnBench, lines: list[tuple[str, str]], answers: list[str], finish: str = "stop"
) -> tuple[Utility, dict[str, object], uuid.UUID, str]:
    """The thread of these lines after its compaction by a model that gives the answers."""
    person, utility = uuid.uuid4(), Utility(answers, finish)
    thread = await bench.thread(person)
    await told(bench, person, thread, lines)
    task = ThreadTask(user_id=person, thread_id=uuid.UUID(thread))
    await care(bench, utility).compact(task)
    return utility, await thread_row(bench, thread), person, thread


@pytest.mark.parametrize(
    ("answer", "finish"),
    [(" ", "stop"), ("Цель: маржа", "length"), ("Цель: маржа", "content_filter")],
    ids=["empty", "cut", "refused"],
)
async def test_a_broken_summary_never_replaces_the_one_before(
    turn_bench: TurnBench, answer: str, finish: str
) -> None:
    lines = [("user", "Нужна маржа 20 %"), *[("assistant", LONG), ("user", LONG)] * 2]
    _, row, person, thread = await folded(turn_bench, lines, [answer], finish)
    assert (row["summary"], row["summary_upto"]) == ("", None)

    task = ThreadTask(user_id=person, thread_id=uuid.UUID(thread))
    await care(turn_bench, Utility(["Цель: маржа 20 %."])).compact(task)
    kept = await thread_row(turn_bench, thread)
    assert "Цель: маржа 20 %." in str(kept["summary"])


async def test_a_decided_card_reaches_the_summary(turn_bench: TurnBench) -> None:
    decided = "orders.purchase was rejected by the person"
    lines = [
        ("user", "Закажи у Vostok"), ("assistant", "Готово к отправке."), ("server", decided),
        *[("user", LONG), ("assistant", LONG)] * 3,
    ]  # fmt: skip
    utility, _, _, _ = await folded(turn_bench, lines, ["Кратко."])

    assert f"Gorbusha: {decided}" in text_of(utility.requests[0], 1)


async def test_nothing_is_dropped_when_there_is_much_to_fold(turn_bench: TurnBench) -> None:
    lines = [("user", "Начало"), *[("assistant", LONG), ("user", f"МЕТКА {LONG}")] * 8]
    utility, row, _, _ = await folded(turn_bench, lines, ["Сводка."] * 4)

    read = "".join(text_of(request, 1) for request in utility.requests)
    assert len(utility.requests) > 1
    assert "Сводка." in text_of(utility.requests[1], 1), "the next part goes on from the first"
    assert read.count("МЕТКА") == 7, "every folded question was read; the last one stays"
    assert row["summary_upto"] is not None


async def test_the_last_answer_stays_though_it_is_long(turn_bench: TurnBench) -> None:
    lines = [
        ("user", LONG), ("assistant", LONG), ("user", "Покажи товары"), ("assistant", TABLE),
    ]  # fmt: skip
    _, row, person, thread = await folded(turn_bench, lines, ["Кратко."])
    assert row["summary_upto"] is not None

    turn_bench.model.calls.clear()
    await turn_bench.ask(person, thread, "Отсортируй их по цене")
    request = turn_bench.model.calls[-1]
    read = [text_of(request, i) for i in range(len(request.messages))]

    assert "Покажи товары" in read
    [table] = [text for text in read if text.startswith("Итого по товарам")]
    assert "| Товар 1 |" in table
    assert estimate_tokens(table) <= SEGMENT_CAPS[Segment.RECENT]


async def test_a_summary_of_the_asked_length_is_kept_whole(turn_bench: TurnBench) -> None:
    summary = "слово " * 249 + "НЕЗАКОНЧЕНО"
    lines = [("user", "Вопрос " * 200), *[("assistant", LONG), ("user", LONG)] * 2]
    _, row, _, _ = await folded(turn_bench, lines, [summary])

    assert str(row["summary"]).endswith("НЕЗАКОНЧЕНО")
