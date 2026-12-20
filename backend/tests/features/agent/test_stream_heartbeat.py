"""A silent stream keeps its connection alive with comments; an unsent turn closes its log."""

import asyncio
import json
import uuid
from datetime import timedelta
from typing import cast

import pytest

from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.core.tasks.sender import TaskSender
from gorbusha.features.agent.application.turn_task import TurnPayload
from gorbusha.features.agent.channels.http import turns as turns_http
from gorbusha.features.agent.infrastructure.run_keys import log_key
from gorbusha.features.agent.infrastructure.run_log import RunLog
from tests.features.agent.test_turns_api import started_run
from tests.features.agent.turn_bench import TurnBench
from tests.harness.connections import fetch_rows


class BrokenQueue:
    """An agent queue that cannot take the admitted turn."""

    async def send(self, task: object, payload: TurnPayload) -> str:
        del task, payload
        raise TaskQueueUnavailableError(TaskQueue.AGENT)


def events_of(raw: str) -> list[tuple[str, dict[str, object]]]:
    """The typed events of an SSE body, comments skipped."""
    found = []
    for block in raw.split("\n\n"):
        fields = {}
        for line in block.splitlines():
            if not line or line.startswith(":"):
                continue
            key, separator, value = line.partition(": ")
            if separator:
                fields[key] = value
        if "event" in fields:
            found.append((fields["event"], json.loads(fields.get("data", "{}"))))
    return found


async def test_a_silent_stream_sends_heartbeats_without_logging_them(
    turn_bench: TurnBench, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(turns_http, "HEARTBEAT", timedelta(milliseconds=40))
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    turn_bench.model.held_calls = 1
    turn_bench.model.gate.clear()
    asked = asyncio.create_task(turn_bench.ask(person, thread))
    run_id = await started_run(turn_bench, thread)
    await asyncio.sleep(0.2)
    logged_before = await turn_bench.valkey.xlen(log_key(uuid.UUID(run_id)))
    await asyncio.sleep(0.2)
    logged_after = await turn_bench.valkey.xlen(log_key(uuid.UUID(run_id)))
    turn_bench.model.gate.set()
    answer = await asyncio.wait_for(asked, 10)
    events = events_of(answer.text)
    kept = await turn_bench.valkey.xlen(log_key(uuid.UUID(run_id)))

    assert answer.status_code == 200
    assert answer.text.count(": ping") >= 4
    assert logged_after == logged_before
    assert events[0][0] == "run.started"
    assert events[-1][0] == "run.completed"
    assert kept == len(events)


async def test_a_turn_that_never_reached_the_queue_closes_its_log_at_once(
    turn_bench: TurnBench,
) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    turn_bench.queue.sender = cast("TaskSender", BrokenQueue())
    try:
        refused = await turn_bench.ask(person, thread)
    finally:
        turn_bench.queue.sender = None

    assert (refused.status_code, refused.json()["error"]["code"]) == (503, "agent_unavailable")
    assert len(turn_bench.queue.sent) == 1
    run_id = turn_bench.queue.sent[0].run_id
    rows = await fetch_rows(
        turn_bench.connection,
        "SELECT status, outcome_code FROM agent_runs WHERE id = %s",
        (run_id,),
    )
    events = await RunLog(turn_bench.valkey).after(run_id, 0)

    assert [tuple(row.values()) for row in rows] == [("failed", "failed")]
    assert [event.kind.value for event in events] == ["run.started", "run.failed"]
    assert dict(events[-1].data) == {"code": "failed"}
