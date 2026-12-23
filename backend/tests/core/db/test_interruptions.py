"""A transaction the database breaks off is a retryable outage; a wrong statement is not."""

import asyncio
from datetime import timedelta

import pytest
import sqlalchemy as sa
from sqlalchemy import exc
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.engines import DatabaseProfile
from gorbusha.core.db.errors import DatabaseUnavailableError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.tasks.declaration import TRANSIENT_FAILURES
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_url,
)
from tests.harness.run_slot import RunSlot

IMPATIENT = DatabaseProfile(pool_size=1, statement_timeout=timedelta(milliseconds=100))
LOCK = sa.text("SELECT pg_advisory_xact_lock(:key)")
FIRST_KEY, SECOND_KEY = 7_340_001, 7_340_002


def interrupted(access: DatabaseAccess, reason: str) -> float | None:
    return access.registry.get_sample_value("gorbusha_db_unavailable_total", {"reason": reason})


async def test_a_deadlock_s_victim_is_told_to_retry_and_the_other_commits(
    db: DatabaseAccess,
) -> None:
    both = asyncio.Barrier(2)

    async def lock_in_order(*keys: int) -> None:
        async with db.transactions.begin(TenancyScope()) as session:
            await session.execute(LOCK, {"key": keys[0]})
            await both.wait()
            await session.execute(LOCK, {"key": keys[1]})

    results = await asyncio.gather(
        lock_in_order(FIRST_KEY, SECOND_KEY),
        lock_in_order(SECOND_KEY, FIRST_KEY),
        return_exceptions=True,
    )

    assert sorted(type(result).__name__ for result in results) == [
        "DatabaseUnavailableError",
        "NoneType",
    ]
    assert interrupted(db, "deadlock") == 1.0


async def test_a_statement_over_its_limit_is_told_to_retry(run_slot: RunSlot) -> None:
    async with open_database_access(slot_url(run_slot), ProcessShape(profile=IMPATIENT)) as access:
        await access.gate.verify_at_start()
        with pytest.raises(DatabaseUnavailableError):
            async with access.transactions.begin(TenancyScope(), read_only=True) as session:
                await session.execute(sa.text("SELECT pg_sleep(2)"))

        assert interrupted(access, "statement_timeout") == 1.0


async def lose_the_connection(session: AsyncSession) -> None:
    await session.execute(sa.text("SELECT pg_terminate_backend(pg_backend_pid())"))


async def test_a_connection_lost_midway_is_told_to_retry_and_the_next_one_works(
    db: DatabaseAccess,
) -> None:
    with pytest.raises(DatabaseUnavailableError):
        async with db.transactions.begin(TenancyScope()) as session:
            await lose_the_connection(session)

    async with db.transactions.begin(TenancyScope(), read_only=True) as session:
        assert await session.scalar(sa.text("SELECT 1")) == 1
    assert interrupted(db, "connection_lost") == 1.0


async def test_a_wrong_statement_stays_an_error_of_the_code(db: DatabaseAccess) -> None:
    with pytest.raises(exc.ProgrammingError):
        async with db.transactions.begin(TenancyScope(), read_only=True) as session:
            await session.execute(sa.text("SELECT * FROM no_such_table"))


def test_tasks_deliver_an_interrupted_transaction_again() -> None:
    assert DatabaseUnavailableError in TRANSIENT_FAILURES
