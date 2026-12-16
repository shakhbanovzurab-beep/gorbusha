"""Refusals before the stream, failures, lost workers and resumes (agent step 5a)."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

from gorbusha.core.ai.errors import AiCallError, AiFailure
from gorbusha.features.agent.application.lost_runs import LostRuns
from gorbusha.features.agent.infrastructure.run_keys import FLEET_WORKERS, lease_key, log_key
from gorbusha.features.billing.contracts import TokenRoute
from tests.features.agent.test_turns_api import started_run
from tests.features.agent.turn_bench import TurnBench, stream_of
from tests.harness.connections import fetch_rows


def auth(person: uuid.UUID) -> dict[str, str]:
    """The test's bearer of the person."""
    return {"Authorization": f"Bearer person:{person}"}


async def test_refusals_come_before_the_stream(turn_bench: TurnBench) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)

    empty = await turn_bench.ask(person, thread, "   ")
    stranger = await turn_bench.ask(uuid.uuid4(), thread)
    turn_bench.terms.route = TokenRoute.STOP
    spent = await turn_bench.ask(person, thread)
    turn_bench.terms.route = TokenRoute.WITHIN_ALLOWANCE
    await turn_bench.valkey.delete(FLEET_WORKERS)
    full = await turn_bench.ask(person, thread)

    assert [(a.status_code, a.json()["error"]["code"]) for a in (empty, stranger)] == [
        (422, "question_invalid"),
        (404, "thread_not_found"),
    ]
    assert (spent.status_code, spent.json()["error"]["params"]) == (
        402,
        {"limit": "standard_daily_tokens"},
    )
    assert (full.status_code, full.json()["error"]["code"]) == (429, "agent_busy")
    assert full.headers["Retry-After"] == "5"
    assert turn_bench.queue.sent == []


async def test_a_person_has_at_most_two_runs_at_once(turn_bench: TurnBench) -> None:
    person = uuid.uuid4()
    threads = [await turn_bench.thread(person) for _ in range(3)]
    turn_bench.queue.hold = True
    running = [asyncio.create_task(turn_bench.ask(person, thread)) for thread in threads[:2]]
    for thread in threads[:2]:
        await started_run(turn_bench, thread)

    third = await turn_bench.ask(person, threads[2])

    assert (third.status_code, third.json()["error"]["code"]) == (429, "too_many_runs")
    for task in running:
        task.cancel()
    await asyncio.gather(*running, return_exceptions=True)


async def test_a_failing_model_fails_the_run_once_and_keeps_its_text(turn_bench: TurnBench) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    turn_bench.model.failure = AiCallError(AiFailure.PROVIDER_ERROR)

    events = stream_of(await turn_bench.ask(person, thread))

    assert [kind for kind, _, _ in events].count("run.failed") == 1
    assert events[-1][0:3:2] == ("run.failed", {"code": "model_error"})
    assert "run.completed" not in {kind for kind, _, _ in events}
    kept = await fetch_rows(
        turn_bench.connection,
        "SELECT status, text FROM agent_messages WHERE thread_id = %s AND role = 'assistant'",
        (uuid.UUID(thread),),
    )
    assert [tuple(row.values()) for row in kept] == [("failed", "Hello, world.")]
    history = await turn_bench.http.get(
        f"/v1/agent/threads/{thread}/messages", headers=auth(person)
    )
    answers = [item for item in history.json()["items"] if item["role"] == "assistant"]
    assert [answer["failure"] for answer in answers] == ["model_error"]


async def test_a_lost_worker_s_run_continues_from_its_progress_and_ends_once(
    turn_bench: TurnBench,
) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    turn_bench.queue.hold = True
    asked = asyncio.create_task(turn_bench.ask(person, thread))
    run_id = await started_run(turn_bench, thread)
    await turn_bench.valkey.delete(lease_key(uuid.UUID(thread)))
    later = datetime.now(UTC) + timedelta(seconds=31)
    parts = turn_bench.parts

    async with turn_bench.sweeping() as transactions:
        swept = LostRuns(
            transactions,
            (parts.run_log, parts.leases, parts.fleet),
            parts.telemetry.metrics,
            turn_bench.queue,
            lambda: later,
        )
        first = await swept.sweep()
    assert first == 0
    assert len(turn_bench.queue.continued) == 1
    turn_bench.queue.hold = False
    engine = turn_bench.queue.engine
    assert engine is not None
    await engine.continue_run(turn_bench.queue.continued[0])
    events = stream_of(await asyncio.wait_for(asked, 10))
    async with turn_bench.sweeping() as transactions:
        again = await LostRuns(
            transactions,
            (parts.run_log, parts.leases, parts.fleet),
            parts.telemetry.metrics,
            turn_bench.queue,
            lambda: later,
        ).sweep()

    assert again == 0
    assert events[-1][0:3:2] == (
        "run.completed",
        {"message_id": events[0][2]["reply_id"], "outcome": "answered", "truncated": False},
    )
    row = await fetch_rows(
        turn_bench.connection,
        "SELECT status, outcome_code FROM agent_runs WHERE id = %s",
        (uuid.UUID(run_id),),
    )
    assert [tuple(r.values()) for r in row] == [("completed", "answered")]


async def test_a_lost_run_without_progress_is_failed_process_lost(turn_bench: TurnBench) -> None:
    person, thread = uuid.uuid4(), uuid.uuid4()
    run_id = uuid.uuid4()
    await turn_bench.connection.execute(
        "INSERT INTO agent_runs (id, started_at, thread_id, user_id, channel, status)"
        " VALUES (%s, now() - interval '2 minutes', %s, %s, 'web', 'running')",
        (run_id, thread, person),
    )
    later = datetime.now(UTC)
    parts = turn_bench.parts

    async with turn_bench.sweeping() as transactions:
        ended = await LostRuns(
            transactions,
            (parts.run_log, parts.leases, parts.fleet),
            parts.telemetry.metrics,
            turn_bench.queue,
            lambda: later,
        ).sweep()

    row = await fetch_rows(
        turn_bench.connection,
        "SELECT status, outcome_code FROM agent_runs WHERE id = %s",
        (run_id,),
    )
    assert ended == 1
    assert [tuple(r.values()) for r in row] == [("failed", "process_lost")]


async def test_a_stream_resumes_after_the_last_event_seen(turn_bench: TurnBench) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    events = stream_of(await turn_bench.ask(person, thread))
    run_id = events[0][2]["run_id"]
    path = f"/v1/agent/runs/{run_id}/events"

    rest = await turn_bench.http.get(path, headers=auth(person) | {"Last-Event-ID": "1"})
    foreign = await turn_bench.http.get(path, headers=auth(uuid.uuid4()))
    await turn_bench.valkey.delete(log_key(uuid.UUID(run_id)))
    gone = await turn_bench.http.get(path, headers=auth(person))

    assert stream_of(rest) == events[1:]
    assert (foreign.status_code, foreign.json()["error"]["code"]) == (404, "run_not_found")
    assert (gone.status_code, gone.json()["error"]["code"]) == (410, "run_events_gone")


async def test_a_silent_log_ends_with_the_end_the_run_recorded(turn_bench: TurnBench) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    turn_bench.queue.hold = True
    asked = asyncio.create_task(turn_bench.ask(person, thread))
    run_id = await started_run(turn_bench, thread)

    await turn_bench.connection.execute(
        "UPDATE agent_runs SET status = 'completed', outcome_code = 'stopped', ended_at = now()"
        " WHERE id = %s",
        (uuid.UUID(run_id),),
    )
    events = stream_of(await asked)

    assert [kind for kind, _, _ in events] == ["run.started", "run.completed"]
    assert events[-1][1:] == (2, {"message_id": None, "outcome": "stopped", "truncated": False})
