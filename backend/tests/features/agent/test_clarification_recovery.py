"""An answered clarification survives a queue outage and a duplicate resume keeps a live run."""

import json
import uuid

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


def auth(person: uuid.UUID) -> dict[str, str]:
    """The test's bearer of the person."""
    return {"Authorization": f"Bearer person:{person}"}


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
