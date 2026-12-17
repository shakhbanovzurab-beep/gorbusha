"""Leo asks a clarifying question, pauses the run, and continues after the person answers."""

import json
import uuid

from tests.features.agent.tool_doubles import calling, saying
from tests.features.agent.turn_bench import TurnBench, stream_of
from tests.harness.connections import fetch_rows

ASK = (
    "core__ask_user",
    json.dumps(
        {
            "question": "Which categories should I delete?",
            "options": ["My products categories", "Supplier catalogue categories"],
            "allow_free_text": True,
        }
    ),
)
SEARCH = ("notes__search", '{"query": "budget"}')


def auth(person: uuid.UUID) -> dict[str, str]:
    """The test's bearer of the person."""
    return {"Authorization": f"Bearer person:{person}"}


async def test_an_answered_clarification_continues_the_same_run_with_its_context(
    turn_bench: TurnBench,
) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    turn_bench.model.calls.clear()
    turn_bench.model.scripts = [calling(ASK), calling(SEARCH), saying("Deleted.")]

    events = stream_of(await turn_bench.ask(person, thread, "Удали все категории"))
    asked = next(
        data["clarification"] for kind, _, data in events if kind == "clarification.requested"
    )
    paused = next(data for kind, _, data in events if kind == "run.paused")
    clarification_id = uuid.UUID(paused["clarification_id"])
    run_id = uuid.UUID(events[0][2]["run_id"])
    rows = await fetch_rows(
        turn_bench.connection,
        "SELECT status, question, options FROM agent_clarifications WHERE id = %s",
        (clarification_id,),
    )

    assert asked["question"] == "Which categories should I delete?"
    assert asked["options"] == ["My products categories", "Supplier catalogue categories"]
    assert (rows[0]["status"], rows[0]["options"]) == (
        "proposed",
        ["My products categories", "Supplier catalogue categories"],
    )
    one = await turn_bench.http.get(
        f"/v1/agent/clarifications/{clarification_id}", headers=auth(person)
    )
    assert (one.status_code, one.json()["status"]) == (200, "proposed")
    foreign = await turn_bench.http.post(
        f"/v1/agent/clarifications/{clarification_id}/answer",
        json={"answer": "Из Мои товары"},
        headers=auth(uuid.uuid4()),
    )
    assert (foreign.status_code, foreign.json()["error"]["code"]) == (
        404,
        "clarification_not_found",
    )

    answered = await turn_bench.http.post(
        f"/v1/agent/clarifications/{clarification_id}/answer",
        json={"answer": "Из Мои товары"},
        headers=auth(person),
    )
    await turn_bench.queue.settle()
    run = (
        await fetch_rows(
            turn_bench.connection,
            "SELECT status, outcome_code, rounds FROM agent_runs WHERE id = %s",
            (run_id,),
        )
    )[0]
    tail = await turn_bench.http.get(
        f"/v1/agent/runs/{run_id}/events",
        headers=auth(person) | {"Last-Event-ID": str(events[-1][1])},
    )
    reply = await fetch_rows(
        turn_bench.connection,
        "SELECT text FROM agent_messages WHERE run_id = %s AND role = 'assistant'"
        " AND tool_calls IS NULL",
        (run_id,),
    )

    assert answered.status_code == 200, answered.text
    assert (answered.json()["status"], answered.json()["answer"]) == (
        "answered",
        "Из Мои товары",
    )
    assert (run["status"], run["outcome_code"], run["rounds"]) == ("completed", "answered", 3)
    assert len(turn_bench.model.calls) == 3
    seen = "".join(
        "".join(getattr(part, "text", "") for part in message.parts)
        for message in turn_bench.model.calls[1].messages
    )
    assert "Удали все категории" in seen
    assert '"answer":"Из Мои товары"' in seen
    tail_events = stream_of(tail)
    assert any(kind == "text.delta" for kind, _, _ in tail_events)
    assert tail_events[-1][0] == "run.completed"
    assert [row["text"] for row in reply] == ["Deleted."]


async def test_a_clarification_cannot_be_answered_twice(turn_bench: TurnBench) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    turn_bench.model.calls.clear()
    turn_bench.model.scripts = [calling(ASK), saying("Ok.")]

    events = stream_of(await turn_bench.ask(person, thread, "Which categories?"))
    paused = next(data for kind, _, data in events if kind == "run.paused")
    clarification_id = uuid.UUID(paused["clarification_id"])
    first = await turn_bench.http.post(
        f"/v1/agent/clarifications/{clarification_id}/answer",
        json={"answer": "My products categories"},
        headers=auth(person),
    )
    second = await turn_bench.http.post(
        f"/v1/agent/clarifications/{clarification_id}/answer",
        json={"answer": "Supplier catalogue categories"},
        headers=auth(person),
    )
    await turn_bench.queue.settle()

    assert first.status_code == 200
    assert (second.status_code, second.json()["error"]["code"]) == (
        409,
        "clarification_not_pending",
    )
