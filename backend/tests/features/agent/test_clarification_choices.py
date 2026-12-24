"""A clarifying question that accepts several options, and what each question refuses."""

import json
import uuid

import pytest

from gorbusha.features.agent.domain.clarifications import (
    ANSWER_MAX,
    PersonAnswer,
    QuestionForm,
    answer_text,
)
from tests.features.agent.tool_doubles import calling, saying
from tests.features.agent.turn_bench import TurnBench, stream_of

OPTIONS = ("Suppliers", "My products", "Sales")
MANY = QuestionForm(OPTIONS, allow_free_text=True, allow_multiple=True)
ONE = QuestionForm(OPTIONS, allow_free_text=True, allow_multiple=False)
CLOSED = QuestionForm(OPTIONS, allow_free_text=False, allow_multiple=True)


@pytest.mark.parametrize(
    ("form", "answer", "stored"),
    [
        (MANY, PersonAnswer(("Sales", "Suppliers")), "Suppliers\nSales"),
        (MANY, PersonAnswer(("Sales",), " and\n returns "), "Sales\nand returns"),
        (MANY, PersonAnswer(("Sales", "Sales"), "Sales"), "Sales"),
        (MANY, PersonAnswer((), "Returns"), "Returns"),
        (MANY, PersonAnswer(("Returns",)), None),
        (MANY, PersonAnswer(), None),
        (MANY, PersonAnswer((), "x" * (ANSWER_MAX + 1)), None),
        (ONE, PersonAnswer(("Sales",)), "Sales"),
        (ONE, PersonAnswer((), " Returns "), "Returns"),
        (ONE, PersonAnswer(("Sales", "Suppliers")), None),
        (ONE, PersonAnswer(("Sales",), "and returns"), None),
        (CLOSED, PersonAnswer(("Sales", "Suppliers")), "Suppliers\nSales"),
        (CLOSED, PersonAnswer((), "Sales"), "Sales"),
        (CLOSED, PersonAnswer(("Sales",), "and returns"), None),
    ],
)
def test_an_answer_is_stored_one_option_per_line_or_refused(
    form: QuestionForm, answer: PersonAnswer, stored: str | None
) -> None:
    assert answer_text(form, answer) == stored


async def _asked(
    turn_bench: TurnBench, person: uuid.UUID, extra: dict[str, bool]
) -> dict[str, object]:
    """The question a run paused on."""
    question = {"question": "Where to look?", "options": list(OPTIONS)} | extra
    thread = await turn_bench.thread(person)
    turn_bench.model.calls.clear()
    turn_bench.model.scripts = [
        calling(("core__ask_user", json.dumps(question))),
        saying("Found."),
    ]
    events = stream_of(await turn_bench.ask(person, thread, "Find the lowest prices"))
    card = next(data["clarification"] for kind, _, data in events if kind.startswith("clarif"))
    assert isinstance(card, dict)
    return card


async def test_several_chosen_options_reach_the_model_together(turn_bench: TurnBench) -> None:
    person = uuid.uuid4()
    card = await _asked(turn_bench, person, {"allow_multiple": True})
    address = f"/v1/agent/clarifications/{card['id']}/answer"
    headers = {"Authorization": f"Bearer person:{person}"}
    body = {"choices": ["Sales", "Suppliers"], "answer": "only phones"}

    unknown = await turn_bench.http.post(address, json={"choices": ["Mail"]}, headers=headers)
    empty = await turn_bench.http.post(address, json={}, headers=headers)
    answered = await turn_bench.http.post(address, json=body, headers=headers)
    repeated = await turn_bench.http.post(address, json=body, headers=headers)
    await turn_bench.queue.settle()

    refused = [reply.json()["error"]["code"] for reply in (unknown, empty)]
    seen = "".join(
        getattr(part, "text", "")
        for message in turn_bench.model.calls[1].messages
        for part in message.parts
    )
    assert card["allow_multiple"] is True
    assert [unknown.status_code, empty.status_code] == [422, 422]
    assert refused == ["clarification_answer_invalid"] * 2
    assert answered.status_code == 200, answered.text
    assert answered.json()["answer"] == "Suppliers\nSales\nonly phones"
    assert repeated.status_code == 200, repeated.text
    assert r'"answer":"Suppliers\nSales\nonly phones"' in seen


async def test_a_question_accepts_one_option_unless_leo_says_otherwise(
    turn_bench: TurnBench,
) -> None:
    person = uuid.uuid4()
    card = await _asked(turn_bench, person, {})
    address = f"/v1/agent/clarifications/{card['id']}/answer"
    headers = {"Authorization": f"Bearer person:{person}"}

    both = await turn_bench.http.post(
        address, json={"choices": ["Sales", "Suppliers"]}, headers=headers
    )
    one = await turn_bench.http.post(address, json={"choices": ["Sales"]}, headers=headers)
    await turn_bench.queue.settle()

    assert card["allow_multiple"] is False
    assert (both.status_code, both.json()["error"]["code"]) == (
        422,
        "clarification_answer_invalid",
    )
    assert (one.status_code, one.json()["answer"]) == (200, "Sales")
