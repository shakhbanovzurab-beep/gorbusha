"""Long turns continue across worker segments and recover from a lost worker."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from gorbusha.features.agent.application import steps_checkpoint
from gorbusha.features.agent.application.lost_runs import LostRuns
from gorbusha.features.agent.domain.runs import TURN_DEADLINE
from gorbusha.features.agent.infrastructure.run_keys import lease_key
from tests.features.agent.action_bench import ActionBench
from tests.features.agent.tool_doubles import ProbeTools, calling, saying
from tests.features.agent.turn_bench import TurnBench, stream_of
from tests.harness.connections import fetch_rows

SEARCH_ONE = ("notes__search", '{"query": "one"}')
SEARCH_TWO = ("notes__search", '{"query": "two"}')
MOVE_ANNA = ("tasks__move", '{"query": "Anna"}')
MOVE_BORIS = ("tasks__move", '{"query": "Boris"}')
MOVE_IRIS = ("tasks__move", '{"query": "Iris"}')


@pytest.fixture
def probe_tools() -> ProbeTools:
    """The probe with its reversible write for the auto-write tests."""
    return ProbeTools(reversible=True)


async def test_a_long_turn_continues_across_segments_without_a_command(
    turn_bench: TurnBench, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(steps_checkpoint, "SEGMENT_SOFT", timedelta(0))
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    turn_bench.model.scripts = [
        calling(SEARCH_ONE),
        calling(SEARCH_TWO),
        saying("Both done."),
    ]

    events = stream_of(await turn_bench.ask(person, thread, "Look up both."))
    await turn_bench.queue.settle()
    run = (
        await fetch_rows(
            turn_bench.connection,
            "SELECT id, status, outcome_code, rounds, tool_calls FROM agent_runs"
            " WHERE thread_id = %s",
            (uuid.UUID(thread),),
        )
    )[0]
    rows = await fetch_rows(
        turn_bench.connection,
        "SELECT role, text FROM agent_messages WHERE thread_id = %s"
        " AND run_id = %s AND role IN ('assistant', 'tool') ORDER BY created_at, id",
        (uuid.UUID(thread), run["id"]),
    )
    progress = await fetch_rows(
        turn_bench.connection,
        "SELECT run_id FROM agent_run_progress WHERE run_id = %s",
        (run["id"],),
    )

    assert events[-1][0] == "run.completed"
    assert events[-1][2]["outcome"] == "answered"
    assert len(turn_bench.queue.continued) == 2
    assert (run["status"], run["outcome_code"], run["rounds"], run["tool_calls"]) == (
        "completed",
        "answered",
        3,
        2,
    )
    assert [row["role"] for row in rows] == [
        "assistant",
        "tool",
        "assistant",
        "tool",
        "assistant",
    ]
    assert rows[-1]["text"] == "Both done."
    assert progress == []
    assert not await turn_bench.valkey.exists(lease_key(uuid.UUID(thread)))


async def test_a_tool_run_after_the_turn_deadline_gets_its_own_deadline(
    turn_bench: TurnBench, monkeypatch: pytest.MonkeyPatch
) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    long_ago = datetime.now(UTC) - TURN_DEADLINE - timedelta(minutes=1)
    await turn_bench.connection.execute(
        "UPDATE agent_threads SET created_at = %s WHERE id = %s",
        (long_ago, uuid.UUID(thread)),
    )
    monkeypatch.setattr(turn_bench.starter, "_clock", lambda: long_ago)
    turn_bench.model.scripts = [calling(SEARCH_ONE), saying("Found it.")]

    events = stream_of(await turn_bench.ask(person, thread, "Look up one."))

    assert turn_bench.tools.ran == ["one"]
    assert [data for kind, _, data in events if kind == "step.failed"] == []
    assert events[-1][0] == "run.completed"


async def test_independent_writes_run_in_parallel(action_bench: ActionBench) -> None:
    turns = action_bench.turns
    turns.tools.targeted = True
    turns.tools.effect_gate.clear()
    person = uuid.uuid4()
    thread = await turns.thread(person)
    turns.model.calls.clear()
    turns.model.scripts = [calling(MOVE_ANNA, MOVE_BORIS), saying("Moved both.")]

    asked = asyncio.create_task(turns.ask(person, thread, "Move Anna and Boris."))
    for _ in range(500):
        if turns.tools.in_flight == 2:
            break
        await asyncio.sleep(0.01)
    assert turns.tools.max_in_flight == 2
    turns.tools.effect_gate.set()
    events = stream_of(await asyncio.wait_for(asked, 10))
    await turns.queue.settle()

    assert events[-1][0:3:2] == (
        "run.completed",
        {
            "message_id": events[0][2]["reply_id"], "outcome": "answered", "truncated": False,
        },
    )  # fmt: skip


async def test_overlapping_writes_keep_the_model_order(action_bench: ActionBench) -> None:
    turns = action_bench.turns
    turns.tools.effect_gate.clear()
    person = uuid.uuid4()
    thread = await turns.thread(person)
    turns.model.calls.clear()
    turns.model.scripts = [calling(MOVE_ANNA, MOVE_BORIS), saying("Moved in order.")]

    asked = asyncio.create_task(turns.ask(person, thread, "Move both in order."))
    for _ in range(500):
        if turns.tools.in_flight == 1:
            break
        await asyncio.sleep(0.01)
    await asyncio.sleep(0.05)
    assert turns.tools.max_in_flight == 1
    turns.tools.effect_gate.set()
    events = stream_of(await asyncio.wait_for(asked, 10))
    await turns.queue.settle()
    made = [data["action"] for kind, _, data in events if kind == "action.updated"]

    assert events[-1][0] == "run.completed"
    assert len(made) == 2
    assert turns.tools.executed == [f"{card['id']}:0" for card in made]


async def test_a_lost_worker_resumes_pending_tools_without_repeating_the_effect(
    action_bench: ActionBench, monkeypatch: pytest.MonkeyPatch
) -> None:
    del monkeypatch
    turns = action_bench.turns
    person = uuid.uuid4()
    thread = await turns.thread(person)
    turns.tools.effect_gate.clear()
    turns.model.calls.clear()
    turns.model.scripts = [calling(MOVE_IRIS), saying("Done.")]
    asked = asyncio.create_task(turns.ask(person, thread, "Move it."))

    async def ready() -> None:
        while True:
            actions = await fetch_rows(
                turns.connection,
                "SELECT status FROM agent_actions WHERE user_id = %s",
                (person,),
            )
            progress = await fetch_rows(
                turns.connection,
                "SELECT checkpoint FROM agent_run_progress WHERE user_id = %s",
                (person,),
            )
            if (
                actions
                and actions[0]["status"] == "executing"
                and progress
                and progress[0]["checkpoint"].get("pending") is not None
            ):
                return
            await asyncio.sleep(0.02)

    await asyncio.wait_for(ready(), 10)
    worker = turns.queue.running[0]
    worker.cancel()
    await asyncio.gather(worker, return_exceptions=True)
    turns.queue.running.remove(worker)
    await turns.valkey.delete(lease_key(uuid.UUID(thread)))
    turns.queue.hold = True
    later = datetime.now(UTC) + timedelta(seconds=31)
    async with turns.sweeping() as transactions:
        swept = LostRuns(
            transactions,
            (turns.parts.run_log, turns.parts.leases, turns.parts.fleet),
            turns.parts.telemetry.metrics,
            turns.queue,
            lambda: later,
        )
        ended = await swept.sweep()
    assert ended == 0
    assert len(turns.queue.continued) == 1
    continuation = turns.queue.continued[0]
    turns.queue.hold = False
    turns.tools.effect_gate.set()
    engine = turns.queue.engine
    assert engine is not None
    await engine.continue_run(continuation)
    events = stream_of(await asyncio.wait_for(asked, 10))
    run_id = events[0][2]["run_id"]
    action = await fetch_rows(
        turns.connection, "SELECT id, status FROM agent_actions WHERE user_id = %s", (person,)
    )
    counts = (
        await fetch_rows(
            turns.connection,
            "SELECT status, outcome_code, rounds FROM agent_runs WHERE id = %s",
            (uuid.UUID(run_id),),
        )
    )[0]

    assert events[-1][0] == "run.completed"
    assert len(turns.model.calls) == 2
    assert len(turns.tools.executed) == 1
    assert len(action) == 1
    assert action[0]["status"] == "succeeded"
    assert (counts["status"], counts["outcome_code"], counts["rounds"]) == (
        "completed",
        "answered",
        2,
    )


async def test_a_card_s_epilogue_continues_across_segments(
    action_bench: ActionBench, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(steps_checkpoint, "SEGMENT_SOFT", timedelta(0))
    person = uuid.uuid4()
    turn = await action_bench.paused_turn(person)
    turns = action_bench.turns
    turns.model.calls.clear()
    turns.model.scripts = [
        calling(("notes__search", '{"query": "epilogue"}')),
        saying("All done."),
    ]

    approved = await action_bench.decide(person, turn["card"], "approve")
    await action_bench.queue.settle()
    await turns.queue.settle()
    run_id = uuid.UUID(turn["run_id"])
    tail = await turns.http.get(
        f"/v1/agent/runs/{run_id}/events",
        headers={"Authorization": f"Bearer person:{person}"},
    )  # fmt: skip
    run = (
        await fetch_rows(
            turns.connection,
            "SELECT status, outcome_code, rounds, tool_calls FROM agent_runs WHERE id = %s",
            (run_id,),
        )
    )[0]
    answer = await fetch_rows(
        turns.connection,
        "SELECT text FROM agent_messages WHERE run_id = %s AND id = %s",
        (run_id, uuid.UUID(turn["events"][0][2]["reply_id"])),
    )

    assert approved.json()["status"] == "succeeded"
    assert len(turns.queue.continued) == 1
    assert len(turns.model.calls) == 2
    assert (run["status"], run["outcome_code"], run["rounds"], run["tool_calls"]) == (
        "completed",
        "answered",
        3,
        2,
    )
    assert [row["text"] for row in answer] == ["All done."]
    assert tail.status_code == 200
