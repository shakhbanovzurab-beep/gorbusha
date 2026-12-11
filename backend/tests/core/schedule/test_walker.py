"""The walk queues each due job once per interval, whatever the races (§12).

Two walkers stand for two scheduler processes; a new walker stands for a restart. The
sender is a recording double: the walk's contract with Valkey is `send_tick`.
"""

import asyncio
from datetime import timedelta

import pytest
from prometheus_client import CollectorRegistry

from gorbusha.core.schedule.metrics import ScheduleMetrics
from gorbusha.core.schedule.walker import ScheduleWalker, WalkResult
from tests.core.schedule.jobs_bench import DAILY, HOURLY, RecordingTicks
from tests.harness.connections import Connection, fetch_rows
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

JOBS = (HOURLY, DAILY)


def walker(
    db: DatabaseAccess, ticks: RecordingTicks, registry: CollectorRegistry | None = None
) -> ScheduleWalker:
    """One scheduler process's walk over the probe jobs."""
    metrics = ScheduleMetrics(registry or CollectorRegistry())
    return ScheduleWalker(db.transactions, ticks, metrics, JOBS)


async def runs(connection: Connection) -> dict[str, bool]:
    """Each job row and whether it has run."""
    rows = await fetch_rows(
        connection, "SELECT job_name, last_run_at IS NOT NULL AS ran FROM schedule_runs"
    )
    return {row["job_name"]: row["ran"] for row in rows}


async def test_two_racing_walks_queue_each_job_once_per_interval(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    ticks = RecordingTicks()
    first, second = walker(db, ticks), walker(db, ticks)
    await asyncio.gather(first.walk(), second.walk())
    await asyncio.gather(first.walk(), second.walk())

    assert sorted(ticks.sent) == sorted([DAILY.name, HOURLY.name])
    assert await runs(run_slot.claimed.connection) == {HOURLY.name: True, DAILY.name: True}


async def test_a_missed_interval_runs_once_after_a_restart(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    ticks = RecordingTicks()
    await walker(db, ticks).walk()
    connection = run_slot.claimed.connection
    await connection.execute("UPDATE schedule_runs SET last_run_at = now() - interval '5 hours'")

    restarted = walker(db, ticks)
    after_restart = await restarted.walk()
    again = await restarted.walk()

    assert after_restart == WalkResult(queued=[HOURLY.name])
    assert again == WalkResult()
    assert ticks.sent.count(HOURLY.name) == 2


async def test_a_job_that_could_not_be_queued_gives_its_claim_back(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    registry = CollectorRegistry()
    failing = RecordingTicks(failing={HOURLY.name})

    failed = await walker(db, failing, registry).walk()
    unclaimed = await runs(run_slot.claimed.connection)
    healthy = RecordingTicks()
    retried = await walker(db, healthy).walk()

    assert failed == WalkResult(queued=[DAILY.name], failed=[HOURLY.name])
    assert unclaimed == {HOURLY.name: False, DAILY.name: True}
    assert retried == WalkResult(queued=[HOURLY.name])
    labels = {"schedule": HOURLY.name, "outcome": "failed"}
    assert registry.get_sample_value("gorbusha_periodic_job_runs_total", labels) == 1


async def test_a_job_still_in_flight_keeps_its_claim_for_this_interval(db: DatabaseAccess) -> None:
    busy = RecordingTicks(in_flight={HOURLY.name})

    skipped = await walker(db, busy).walk()
    later = await walker(db, RecordingTicks()).walk()

    assert skipped == WalkResult(queued=[DAILY.name], skipped=[HOURLY.name])
    assert later == WalkResult()


async def test_a_job_unknown_to_the_code_is_left_alone(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    connection = run_slot.claimed.connection
    await connection.execute(
        "INSERT INTO schedule_runs (job_name, last_run_at) VALUES ('retired.job', '2026-01-01+00')"
    )

    await walker(db, RecordingTicks()).walk()

    rows = await fetch_rows(
        connection, "SELECT last_run_at::date::text AS day FROM schedule_runs "
        "WHERE job_name = 'retired.job'"
    )  # fmt: skip
    assert [row["day"] for row in rows] == ["2026-01-01"]


def test_a_job_declared_twice_is_refused(db: DatabaseAccess) -> None:
    with pytest.raises(ValueError, match=HOURLY.name):
        ScheduleWalker(
            db.transactions, RecordingTicks(), ScheduleMetrics(CollectorRegistry()),
            (HOURLY, HOURLY),
        )  # fmt: skip


async def test_the_interval_is_measured_by_the_database_clock(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    ticks = RecordingTicks()
    await walker(db, ticks).walk()
    connection = run_slot.claimed.connection
    await connection.execute("UPDATE schedule_runs SET last_run_at = now() - interval '59 minutes'")

    early = await walker(db, ticks).walk()

    assert early == WalkResult()
    assert HOURLY.every == timedelta(hours=1)
