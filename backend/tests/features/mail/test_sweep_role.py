"""The reads mail makes across every company run under the sweep role (ADR 0100)."""

from sqlalchemy import func, select

from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.mail.infrastructure.reading_records import Reading
from gorbusha.features.mail.infrastructure.records import Mailbox
from tests.harness.database_access import ProcessShape, open_database_access, slot_url
from tests.harness.run_slot import RunSlot


async def test_the_watcher_and_the_readings_sweep_can_read_their_tables(run_slot: RunSlot) -> None:
    shape = ProcessShape(role=ProcessRole.WORKERS)
    async with open_database_access(slot_url(run_slot), shape) as workers:
        await workers.gate.verify_at_start()
        scope = TenancyScope()
        async with workers.transactions.begin(scope, read_only=True, sweep=True) as session:
            mailboxes = await session.scalar(select(func.count()).select_from(Mailbox))
            readings = await session.scalar(select(func.count()).select_from(Reading))
    assert mailboxes is not None
    assert readings is not None
