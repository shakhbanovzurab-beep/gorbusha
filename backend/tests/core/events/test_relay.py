"""The relay passes each event to every subscriber once (§12, §14 rule 1)."""

import asyncio
import time
import uuid
from datetime import timedelta
from typing import Any

import pytest
from opentelemetry.sdk.trace import TracerProvider
from prometheus_client import CollectorRegistry
from redis.asyncio import Redis

from gorbusha.core.db.errors import DatabaseUnavailableError
from gorbusha.core.events.metrics import EventMetrics
from gorbusha.core.events.relay import OutboxRelay, RelayPass
from gorbusha.core.events.relay_limits import RelayLimits
from gorbusha.core.events.resources import EventResources
from gorbusha.core.events.system import RELAY_OUTBOX
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.core.tasks.queues import TaskQueue
from tests.core.db.tcp_proxy import through
from tests.core.events.bench import Applied, NoteArchived, event_bench, outbox_rows, recording
from tests.core.events.relay_bench import RecordingSender, write_notes
from tests.core.kv.outages import closed_port
from tests.harness.database_access import DatabaseAccess, open_database_access, slot_url
from tests.harness.run_slot import RunSlot


class RelayStoppedError(Exception):
    """The process running a relay pass died in the middle of it."""


async def test_a_pass_queues_one_delivery_per_subscriber_outside_any_transaction(
    valkey: Redis, db: DatabaseAccess, run_slot: RunSlot
) -> None:
    applied = Applied()
    subscribers = [recording("mail.welcome", applied), recording("search.index_note", applied)]
    bench = event_bench(valkey, db, subscribers)
    ids = await write_notes(db.transactions, bench.outbox, 3)
    sender = RecordingSender(db.databases)
    relay = OutboxRelay(bench.resources, sender)

    first = await relay.relay()
    second = await relay.relay()

    assert first == RelayPass(published=ids)
    assert second == RelayPass()
    assert [(task, payload.event_id) for task, payload in sender.sent] == [
        (task, event_id)
        for event_id in ids
        for task in ("events.mail.welcome", "events.search.index_note")
    ]
    assert sender.held_connections == [0] * 6
    rows = await outbox_rows(run_slot.claimed.connection)
    assert [(row["published"], row["attempts"]) for row in rows] == [(True, 0)] * 3
    assert bench.sample("gorbusha_outbox_published_total") == 3


async def test_an_event_nobody_subscribes_to_is_published_without_deliveries(
    valkey: Redis, db: DatabaseAccess, run_slot: RunSlot
) -> None:
    bench = event_bench(valkey, db, [recording("mail.welcome", Applied())])
    async with db.transactions.begin(TenancyScope()) as session:
        archived = await bench.outbox.add(session, NoteArchived(record_id=uuid.uuid4()))
    sender = RecordingSender(db.databases)

    result = await OutboxRelay(bench.resources, sender).relay()

    assert result == RelayPass(published=[archived])
    assert sender.sent == []


async def test_rows_a_pass_holds_are_skipped_by_a_concurrent_pass(
    valkey: Redis, db: DatabaseAccess
) -> None:
    bench = event_bench(valkey, db, [recording("mail.welcome", Applied())])
    ids = await write_notes(db.transactions, bench.outbox, 2)
    concurrent: list[RelayPass] = []

    async def run_concurrent_pass() -> None:
        other = OutboxRelay(bench.resources, RecordingSender(db.databases))
        concurrent.append(await other.relay())

    sender = RecordingSender(db.databases, before_first_send=run_concurrent_pass)
    first = await OutboxRelay(bench.resources, sender).relay()

    assert concurrent == [RelayPass()]
    assert first == RelayPass(published=ids)


async def test_rows_of_a_pass_that_died_return_when_the_lease_ends(
    valkey: Redis, db: DatabaseAccess, run_slot: RunSlot
) -> None:
    lease = timedelta(milliseconds=300)
    bench = event_bench(
        valkey,
        db,
        [recording("mail.welcome", Applied())],
        relay_limits=RelayLimits(lease=lease, drain_budget=lease / 2),
    )
    [event_id] = await write_notes(db.transactions, bench.outbox, 1)
    dying = RecordingSender(db.databases, failures={1: RelayStoppedError()})

    with pytest.raises(RelayStoppedError):
        await OutboxRelay(bench.resources, dying).relay()
    [claimed] = await outbox_rows(run_slot.claimed.connection)
    early = await OutboxRelay(bench.resources, RecordingSender(db.databases)).relay()
    await run_slot.claimed.connection.execute("SELECT pg_sleep(%s)", (0.35,))
    late = await OutboxRelay(bench.resources, RecordingSender(db.databases)).relay()

    assert (claimed["published"], claimed["attempts"]) == (False, 0)
    assert 0 < claimed["due_in"] <= lease.total_seconds()
    assert early == RelayPass()
    assert late == RelayPass(published=[event_id])


async def test_a_database_out_of_reach_stops_the_relay_and_publishes_nothing(
    valkey: Redis, db: DatabaseAccess, run_slot: RunSlot
) -> None:
    bench = event_bench(valkey, db, [recording("mail.welcome", Applied())])
    await write_notes(db.transactions, bench.outbox, 1)
    url = through(slot_url(run_slot), closed_port())

    async with open_database_access(url) as access:
        await access.gate.verify_at_start()
        resources = EventResources(
            catalog=bench.resources.catalog,
            transactions=access.transactions,
            metrics=EventMetrics(CollectorRegistry()),
            tracer_provider=TracerProvider(),
        )
        sender = RecordingSender(access.databases)
        with pytest.raises(DatabaseUnavailableError):
            await OutboxRelay(resources, sender).relay()

    assert sender.sent == []
    assert [row["published"] for row in await outbox_rows(run_slot.claimed.connection)] == [False]


async def test_a_tick_drains_a_thousand_due_rows_within_its_deadline(
    valkey: Redis, db: DatabaseAccess, run_slot: RunSlot
) -> None:
    bench = event_bench(valkey, db, [recording("mail.welcome", Applied())])
    ids = await write_notes(db.transactions, bench.outbox, 1000)
    relay = OutboxRelay(bench.resources, bench.tasks.system.sender)

    started = time.monotonic()
    async with asyncio.timeout(RELAY_OUTBOX.deadline.total_seconds()):
        tick = await relay.relay()
    elapsed = time.monotonic() - started

    assert tick == RelayPass(published=ids)
    assert elapsed < RelayLimits().drain_budget.total_seconds()
    assert await bench.tasks.depth(TaskQueue.DEFAULT) == 1000
    rows = await outbox_rows(run_slot.claimed.connection)
    assert all(row["published"] for row in rows)
    assert bench.sample("gorbusha_outbox_relay_tick_passes_sum") == 10
    assert bench.sample("gorbusha_outbox_relay_tick_rows_sum") == 1000
    assert bench.sample("gorbusha_outbox_relay_budget_exhausted_total") == 0


async def test_a_tick_stops_at_its_budget_and_the_next_one_goes_on(
    valkey: Redis, db: DatabaseAccess
) -> None:
    limits = RelayLimits(batch=2, drain_budget=timedelta(microseconds=1))
    bench = event_bench(valkey, db, [recording("mail.welcome", Applied())], relay_limits=limits)
    ids = await write_notes(db.transactions, bench.outbox, 5)
    relay = OutboxRelay(bench.resources, RecordingSender(db.databases))

    first = await relay.relay()
    second = await relay.relay()

    assert first == RelayPass(published=ids[:2])
    assert second == RelayPass(published=ids[2:4])
    assert bench.sample("gorbusha_outbox_relay_budget_exhausted_total") == 2


async def test_a_queue_outage_ends_the_tick_after_its_pass(
    valkey: Redis, db: DatabaseAccess, run_slot: RunSlot
) -> None:
    bench = event_bench(
        valkey, db, [recording("mail.welcome", Applied())], relay_limits=RelayLimits(batch=2)
    )
    ids = await write_notes(db.transactions, bench.outbox, 4)
    sender = RecordingSender(
        db.databases, failures={1: TaskQueueUnavailableError(TaskQueue.DEFAULT)}
    )

    tick = await OutboxRelay(bench.resources, sender).relay()

    assert tick == RelayPass(held_back=ids[:1], released=ids[1:2])
    rows = await outbox_rows(run_slot.claimed.connection)
    assert [(row["published"], row["attempts"]) for row in rows] == [(False, 1)] + [(False, 0)] * 3
    assert bench.sample("gorbusha_outbox_relay_tick_passes_sum") == 1


@pytest.mark.parametrize(
    "limits",
    [
        {"batch": 0},
        {"lease": timedelta(0)},
        {"longest_pause": timedelta(seconds=-1)},
        {"drain_budget": timedelta(0)},
        {"drain_budget": timedelta(seconds=30)},
    ],
)
def test_relay_limits_are_positive(limits: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="relay"):
        RelayLimits(**limits)
