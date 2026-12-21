"""Leo asks a clarifying question, pauses the run, and continues after the person answers."""

import json
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from gorbusha.core.db.transactions import Transactions
from gorbusha.features.agent.application.clarification_sweeps import ClarificationSweeps
from gorbusha.features.agent.application.run_close import RunCloser
from gorbusha.features.agent.infrastructure.turn_graph import paused_terms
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
    history = await turn_bench.http.get(
        f"/v1/agent/threads/{thread}/messages", headers=auth(person)
    )
    answer_row = next(
        row
        for row in history.json()["items"]
        if row["role"] == "assistant" and row["clarification"] is not None
    )
    assert answer_row["clarification"]["id"] == str(clarification_id)
    assert answer_row["clarification"]["status"] == "proposed"
    assert answer_row["clarification"]["question"] == "Which categories should I delete?"
    assert answer_row["clarification"]["options"] == [
        "My products categories",
        "Supplier catalogue categories",
    ]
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
    history = await turn_bench.http.get(
        f"/v1/agent/threads/{thread}/messages", headers=auth(person)
    )
    answer_row = next(
        row
        for row in history.json()["items"]
        if row["role"] == "assistant" and row["clarification"] is not None
    )
    assert (answer_row["clarification"]["status"], answer_row["clarification"]["answer"]) == (
        "answered",
        "Из Мои товары",
    )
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


def _sweeps(
    turn_bench: TurnBench, transactions: Transactions, clock: Callable[[], datetime]
) -> ClarificationSweeps:
    closer = RunCloser(
        (transactions, turn_bench.parts.outbox),
        (turn_bench.parts.run_log, turn_bench.parts.frames),
        clock=clock,
    )
    return ClarificationSweeps(transactions, (turn_bench.queue, closer), clock=clock)


async def test_an_answer_whose_queue_is_down_returns_503_and_the_same_retry_resumes(
    turn_bench: TurnBench,
) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    turn_bench.model.calls.clear()
    turn_bench.model.scripts = [calling(ASK), saying("Finished.")]
    events = stream_of(await turn_bench.ask(person, thread, "Which categories?"))
    paused = next(data for kind, _, data in events if kind == "run.paused")
    clarification_id = uuid.UUID(paused["clarification_id"])
    run_id = uuid.UUID(events[0][2]["run_id"])
    answer = {"answer": "My products categories"}
    turn_bench.queue.fail = True

    failed = await turn_bench.http.post(
        f"/v1/agent/clarifications/{clarification_id}/answer",
        json=answer,
        headers=auth(person),
    )
    stored = (
        await fetch_rows(
            turn_bench.connection,
            "SELECT c.status AS clarification, r.status AS run"
            " FROM agent_clarifications c JOIN agent_runs r ON r.id = c.run_id"
            " WHERE c.id = %s",
            (clarification_id,),
        )
    )[0]

    assert failed.status_code == 503
    assert failed.json()["error"]["code"] == "agent_unavailable"
    assert (stored["clarification"], stored["run"]) == ("answered", "paused")

    turn_bench.queue.fail = False
    retried = await turn_bench.http.post(
        f"/v1/agent/clarifications/{clarification_id}/answer",
        json=answer,
        headers=auth(person),
    )
    await turn_bench.queue.settle()
    run = (
        await fetch_rows(
            turn_bench.connection,
            "SELECT status, outcome_code FROM agent_runs WHERE id = %s",
            (run_id,),
        )
    )[0]
    other = await turn_bench.http.post(
        f"/v1/agent/clarifications/{clarification_id}/answer",
        json={"answer": "Supplier catalogue categories"},
        headers=auth(person),
    )

    assert retried.status_code == 200
    assert (run["status"], run["outcome_code"]) == ("completed", "answered")
    assert (other.status_code, other.json()["error"]["code"]) == (
        409,
        "clarification_not_pending",
    )


async def test_a_lost_resume_does_not_forget_a_running_runs_frame(
    turn_bench: TurnBench,
) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    turn_bench.model.calls.clear()
    turn_bench.model.scripts = [calling(ASK), saying("Never reached.")]
    events = stream_of(await turn_bench.ask(person, thread, "Which categories?"))
    run_id = uuid.UUID(events[0][2]["run_id"])
    await turn_bench.connection.execute(
        "UPDATE agent_runs SET status = 'running' WHERE id = %s", (run_id,)
    )
    closer = RunCloser(
        (turn_bench.db.transactions, turn_bench.parts.outbox),
        (turn_bench.parts.run_log, turn_bench.parts.frames),
    )

    await closer.lose_paused(person, run_id, uuid.UUID(thread))

    status = (
        await fetch_rows(
            turn_bench.connection, "SELECT status FROM agent_runs WHERE id = %s", (run_id,)
        )
    )[0]["status"]
    assert status == "running"
    assert await paused_terms(turn_bench.parts.graph, run_id) is not None


async def test_an_expired_question_closes_its_paused_run_and_history_shows_it(
    turn_bench: TurnBench,
) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    turn_bench.model.calls.clear()
    turn_bench.model.scripts = [calling(ASK), saying("Never reached.")]

    events = stream_of(await turn_bench.ask(person, thread, "Which categories?"))
    paused = next(data for kind, _, data in events if kind == "run.paused")
    clarification_id = uuid.UUID(paused["clarification_id"])
    run_id = uuid.UUID(events[0][2]["run_id"])
    await turn_bench.connection.execute(
        "UPDATE agent_clarifications SET expires_at = %s WHERE id = %s",
        (datetime.now(UTC) - timedelta(minutes=1), clarification_id),
    )
    future = datetime.now(UTC) + timedelta(minutes=1)
    async with turn_bench.sweeping() as transactions:
        moved = await _sweeps(turn_bench, transactions, lambda: future).sweep()

    run = (
        await fetch_rows(
            turn_bench.connection,
            "SELECT status, outcome_code FROM agent_runs WHERE id = %s",
            (run_id,),
        )
    )[0]
    clarification = (
        await fetch_rows(
            turn_bench.connection,
            "SELECT status FROM agent_clarifications WHERE id = %s",
            (clarification_id,),
        )
    )[0]
    history = await turn_bench.http.get(
        f"/v1/agent/threads/{thread}/messages", headers=auth(person)
    )
    answer_row = next(
        row
        for row in history.json()["items"]
        if row["role"] == "assistant" and row["clarification"] is not None
    )
    tail = await turn_bench.http.get(
        f"/v1/agent/runs/{run_id}/events",
        headers=auth(person) | {"Last-Event-ID": str(events[-1][1])},
    )
    tail_events = stream_of(tail)

    assert moved == 1
    assert (run["status"], run["outcome_code"]) == ("completed", "clarification_expired")
    assert clarification["status"] == "expired"
    assert answer_row["clarification"]["status"] == "expired"
    assert tail_events[-1][0] == "run.completed"


async def test_an_answered_question_is_handed_over_again_when_its_resume_was_lost(
    turn_bench: TurnBench,
) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    turn_bench.model.calls.clear()
    turn_bench.model.scripts = [calling(ASK), saying("Finished.")]
    events = stream_of(await turn_bench.ask(person, thread, "Which categories?"))
    paused = next(data for kind, _, data in events if kind == "run.paused")
    clarification_id = uuid.UUID(paused["clarification_id"])
    run_id = uuid.UUID(events[0][2]["run_id"])
    turn_bench.queue.hold = True
    answered = await turn_bench.http.post(
        f"/v1/agent/clarifications/{clarification_id}/answer",
        json={"answer": "My products categories"},
        headers=auth(person),
    )
    assert answered.status_code == 200
    assert turn_bench.queue.clarifications
    future = datetime.now(UTC) + timedelta(minutes=2)
    turn_bench.queue.hold = False
    async with turn_bench.sweeping() as transactions:
        moved = await _sweeps(turn_bench, transactions, lambda: future).sweep()
    await turn_bench.queue.settle()

    run = (
        await fetch_rows(
            turn_bench.connection,
            "SELECT status, outcome_code FROM agent_runs WHERE id = %s",
            (run_id,),
        )
    )[0]
    answer = (
        await fetch_rows(
            turn_bench.connection,
            "SELECT text FROM agent_messages WHERE run_id = %s AND role = 'assistant'"
            " AND tool_calls IS NULL",
            (run_id,),
        )
    )[0]

    assert moved == 1
    assert (run["status"], run["outcome_code"]) == ("completed", "answered")
    assert answer["text"] == "Finished."
