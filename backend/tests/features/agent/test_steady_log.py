"""The engine's log over a Valkey that fails: nothing lost, nothing twice, and no false calm."""

import asyncio
import uuid
from collections.abc import Sequence
from datetime import timedelta

import pytest
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as ValkeyGoneError
from redis.exceptions import ResponseError

from gorbusha.features.agent.application import run_engine
from gorbusha.features.agent.domain.stream import EventKind, StreamEvent
from gorbusha.features.agent.infrastructure.run_log import RunLog
from gorbusha.features.agent.infrastructure.steady_log import OUTAGE_PAUSE, SteadyLog
from tests.features.agent.turn_bench import TurnBench, stream_of


class FailingLog(RunLog):
    """The run log whose next sends fail: before the server took the events, or after."""

    def __init__(self, valkey: Redis) -> None:
        super().__init__(valkey)
        self.failures: list[str] = []

    async def append(self, run_id: uuid.UUID, events: Sequence[StreamEvent]) -> None:
        failure = self.failures.pop(0) if self.failures else ""
        if failure == "lost":
            raise ValkeyGoneError
        await super().append(run_id, events)
        if failure == "unanswered":
            raise ValkeyGoneError


def said(number: int) -> StreamEvent:
    """A piece of an answer."""
    return StreamEvent(number, EventKind.TEXT_DELTA, {"text": str(number)})


@pytest.mark.parametrize("failure", ["lost", "unanswered"])
async def test_events_an_outage_kept_back_come_once_and_in_order(
    valkey: Redis, failure: str
) -> None:
    run, inner = uuid.uuid4(), FailingLog(valkey)
    log = SteadyLog(inner)

    await log.append(run, (said(1),))
    inner.failures = [failure]
    await log.append(run, (said(2),))
    await log.append(run, (said(3),))
    during = [event.seq for event in await inner.after(run, 0)]
    await asyncio.sleep(OUTAGE_PAUSE.total_seconds())
    await log.append(run, (said(4),))

    assert during == ([1] if failure == "lost" else [1, 2])
    assert [event.seq for event in await inner.after(run, 0)] == [1, 2, 3, 4]


async def test_the_end_waits_for_the_server_and_then_gives_up(valkey: Redis) -> None:
    run, inner = uuid.uuid4(), FailingLog(valkey)
    end = StreamEvent(2, EventKind.RUN_COMPLETED, {"outcome": "answered"})

    inner.failures = ["lost", "lost"]
    await SteadyLog(inner).append(run, (said(1), end))
    assert [event.seq for event in await inner.after(run, 0)] == [1, 2]

    inner.failures = ["lost"] * 9
    with pytest.raises(ValkeyGoneError):
        await SteadyLog(inner, patience=timedelta(0)).append(uuid.uuid4(), (end,))


async def test_a_number_another_worker_wrote_is_no_outage(valkey: Redis) -> None:
    run, inner = uuid.uuid4(), FailingLog(valkey)
    await inner.append(run, (said(5),))

    with pytest.raises(ResponseError):
        await SteadyLog(inner).append(run, (said(4),))


async def test_a_stream_whose_end_never_came_gets_the_whole_answer(
    turn_bench: TurnBench, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Deaf(SteadyLog):
        """Valkey goes away after the first words and stays away."""

        async def append(self, run_id: uuid.UUID, events: Sequence[StreamEvent]) -> None:
            if any(event.kind is EventKind.RUN_COMPLETED for event in events):
                raise ValkeyGoneError
            if events[0].seq == 2:
                await super().append(run_id, events)

    monkeypatch.setattr(run_engine, "SteadyLog", Deaf)
    turn_bench.model.pause = 0.1
    person = uuid.uuid4()

    events = stream_of(await turn_bench.ask(person, await turn_bench.thread(person)))

    assert [kind for kind, _, _ in events] == [
        "run.started", "text.delta", "text.replace", "run.completed",
    ]  # fmt: skip
    assert events[1][2]["text"] != "Hello, world."
    assert events[2][2]["text"] == "Hello, world."
    assert [number for _, number, _ in events] == [1, 2, 3, 4]
