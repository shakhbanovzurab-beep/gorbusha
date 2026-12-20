"""A worker lost in the middle of a stream does not leave a duplicated answer in the live log."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

from gorbusha.features.agent.application.lost_runs import LostRuns
from gorbusha.features.agent.infrastructure.run_keys import lease_key, log_key
from tests.features.agent.test_turns_api import started_run
from tests.features.agent.tool_doubles import saying
from tests.features.agent.turn_bench import TurnBench, stream_of
from tests.harness.connections import fetch_rows


async def test_a_lost_worker_mid_stream_replaces_the_partial_answer(
    turn_bench: TurnBench,
) -> None:
    person = uuid.uuid4()
    thread = await turn_bench.thread(person)
    turn_bench.model.scripts = [saying("Partial answer."), saying("Full answer.")]
    turn_bench.model.held_calls = 1
    turn_bench.model.gate.clear()
    asked = asyncio.create_task(turn_bench.ask(person, thread))
    run_id = await started_run(turn_bench, thread)
    # Первый кусок уже в журнале: воркер держит поток перед вторым куском.
    for _ in range(100):
        if await turn_bench.valkey.xlen(log_key(uuid.UUID(run_id))) >= 2:
            break
        await asyncio.sleep(0.02)

    worker = turn_bench.queue.running[0]
    worker.cancel()
    await asyncio.gather(worker, return_exceptions=True)
    turn_bench.queue.running.remove(worker)
    turn_bench.queue.hold = True
    await turn_bench.valkey.delete(lease_key(uuid.UUID(thread)))
    later = datetime.now(UTC) + timedelta(seconds=31)
    async with turn_bench.sweeping() as transactions:
        parts = turn_bench.parts
        moved = await LostRuns(
            transactions,
            (parts.run_log, parts.leases, parts.fleet),
            parts.telemetry.metrics,
            turn_bench.queue,
            lambda: later,
        ).sweep()
    assert moved == 0
    assert len(turn_bench.queue.continued) == 1
    turn_bench.queue.hold = False
    engine = turn_bench.queue.engine
    assert engine is not None
    await engine.continue_run(turn_bench.queue.continued[0])
    events = stream_of(await asyncio.wait_for(asked, 10))

    replaced = [data["text"] for kind, _, data in events if kind == "text.replace"]
    deltas = [data["text"] for kind, _, data in events if kind == "text.delta"]
    answer = (
        await fetch_rows(
            turn_bench.connection,
            "SELECT text FROM agent_messages WHERE run_id = %s AND role = 'assistant'"
            " AND tool_calls IS NULL",
            (uuid.UUID(run_id),),
        )
    )[0]
    assert replaced
    assert replaced[-1] == ""
    assert deltas[-1] == "Full answer."
    assert answer["text"] == "Full answer."
    assert events[-1][0] == "run.completed"
