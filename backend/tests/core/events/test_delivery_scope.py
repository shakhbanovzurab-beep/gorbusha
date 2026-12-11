"""A consumer that names its effect's scope from the event is delivered in that scope (§12).

The event's own scope is its producer's; a lifecycle consumer — tasks following a member's
departure — writes the departed person's and their workspace's rows, so its delivery runs
as them, with the delivery mark in the same transaction.
"""

import uuid
from datetime import timedelta

import sqlalchemy as sa
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.relay import OutboxRelay
from gorbusha.core.events.subscriptions import EventSubscription, ReceivedEvent
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.tasks.queues import TaskQueue
from tests.core.events.bench import NoteWritten, event_bench, runs
from tests.core.events.test_delivery import write_note_with_effect
from tests.core.tasks.workbench import eventually, running
from tests.harness.database_access import DatabaseAccess

CONSUMER = "probe.as_named"
SETTINGS = sa.text("SELECT current_setting('app.user_id'), current_setting('app.org_id')")
PERSON = uuid.UUID("0190f0f0-0000-7000-8000-0000000000aa")
COMPANY = uuid.UUID("0190f0f0-0000-7000-8000-0000000000bb")


def as_named(event: NoteWritten, scope: TenancyScope) -> TenancyScope:
    """The scope of the probe's effect: a person and a company the event stands for."""
    del event
    return TenancyScope(PERSON, COMPANY)


async def test_a_consumer_is_delivered_in_the_scope_it_names(
    valkey: Redis, db: DatabaseAccess, probe_table: sa.TableClause
) -> None:
    seen: list[tuple[str, str]] = []

    async def handle(session: AsyncSession, received: ReceivedEvent[NoteWritten]) -> None:
        del received
        row = (await session.execute(SETTINGS)).one()
        seen.append((row[0], row[1]))

    subscription = EventSubscription(
        consumer=CONSUMER, event=NoteWritten, queue=TaskQueue.DEFAULT,
        deadline=timedelta(seconds=30), handle=handle, scope=as_named,
    )  # fmt: skip
    bench = event_bench(valkey, db, [subscription])
    await write_note_with_effect(bench, db, probe_table)

    async with running(bench.tasks.broker()):
        await OutboxRelay(bench.resources, bench.tasks.system.sender).relay()
        await eventually(runs(bench, TaskQueue.DEFAULT, subscription.task_name, "succeeded"))

    assert seen == [(str(PERSON), str(COMPANY))]
