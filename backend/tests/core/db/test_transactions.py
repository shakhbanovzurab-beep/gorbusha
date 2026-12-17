"""Transactions in the database of a scope: scope settings, read-only mode, commit and rollback."""

import uuid

import pytest
import sqlalchemy as sa
from sqlalchemy import exc

from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.db import transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_url,
)
from tests.harness.run_slot import RunSlot

SCOPE_SETTINGS = sa.text(
    "SELECT current_setting('statement_timeout') AS statement_timeout, "
    "current_setting('transaction_read_only') AS read_only, "
    "current_setting('jit') AS jit, "
    "app_user_id() AS user_id, app_org_id() AS org_id"
)


class ProbeError(Exception):
    """An error the block of a transaction raises on purpose."""


async def test_the_first_statement_sets_the_scope_of_the_transaction(db: DatabaseAccess) -> None:
    scope = TenancyScope(user_id=uuid.uuid4(), org_id=uuid.uuid4())

    async with db.transactions.begin(scope) as session:
        row = (await session.execute(SCOPE_SETTINGS)).one()

    assert row.statement_timeout == "10s"
    assert row.read_only == "off"
    assert row.jit == "off"
    assert (row.user_id, row.org_id) == (scope.user_id, scope.org_id)


async def test_a_scope_without_account_and_company_reads_as_null(db: DatabaseAccess) -> None:
    async with db.transactions.begin(TenancyScope()) as session:
        row = (await session.execute(SCOPE_SETTINGS)).one()

    assert (row.user_id, row.org_id) == (None, None)


async def write_in_read_only(access: DatabaseAccess) -> None:
    """Try to create a temporary table in a read-only transaction."""
    async with access.transactions.begin(TenancyScope(), read_only=True) as session:
        assert (await session.execute(SCOPE_SETTINGS)).one().read_only == "on"
        await session.execute(sa.text("CREATE TEMPORARY TABLE probe_write (id integer)"))


async def insert_then_fail(access: DatabaseAccess, table: sa.TableClause) -> None:
    """Insert a row, then fail inside the same transaction."""
    record = {"id": uuid.uuid4(), "org_id": None, "note": "rolled back"}
    async with access.transactions.begin(TenancyScope()) as session:
        await session.execute(sa.insert(table).values(record))
        raise ProbeError


async def test_a_read_only_transaction_refuses_to_write(db: DatabaseAccess) -> None:
    with pytest.raises(exc.InternalError, match="read-only transaction"):
        await write_in_read_only(db)


async def test_the_block_commits_on_exit(db: DatabaseAccess, probe_table: sa.TableClause) -> None:
    record = {"id": uuid.uuid4(), "org_id": None, "note": "committed"}
    async with db.transactions.begin(TenancyScope()) as session:
        await session.execute(sa.insert(probe_table).values(record))

    async with db.transactions.begin(TenancyScope(), read_only=True) as session:
        notes = (await session.execute(sa.select(probe_table.c.note))).scalars().all()

    assert notes == ["committed"]


async def test_an_error_in_the_block_rolls_back(
    db: DatabaseAccess, probe_table: sa.TableClause
) -> None:
    with pytest.raises(ProbeError):
        await insert_then_fail(db, probe_table)

    async with db.transactions.begin(TenancyScope(), read_only=True) as session:
        count = (
            await session.execute(sa.select(sa.func.count()).select_from(probe_table))
        ).scalar()

    assert count == 0


async def test_workers_get_their_longer_statement_timeout(run_slot: RunSlot) -> None:
    async with open_database_access(
        slot_url(run_slot), ProcessShape(role=ProcessRole.WORKERS)
    ) as access:
        await access.gate.verify_at_start()
        async with access.transactions.begin(TenancyScope()) as session:
            row = (await session.execute(SCOPE_SETTINGS)).one()

    assert row.statement_timeout == "1min"


def test_the_sweep_scope_sets_what_every_scope_sets_and_then_the_role() -> None:
    assert transactions.SWEEP_SCOPE_STATEMENT.text == transactions.SCOPE_SETTINGS + (
        ", set_config('role', :role, true)"
    )


async def test_use_scope_switches_the_scope_and_restores_it_after_an_error(
    db: DatabaseAccess,
) -> None:
    outer = TenancyScope(user_id=uuid.uuid4(), org_id=uuid.uuid4())
    inner = TenancyScope(user_id=uuid.uuid4(), org_id=uuid.uuid4())

    async with db.transactions.begin(outer) as session:
        async with db.transactions.use_scope(session, inner):
            row = (await session.execute(SCOPE_SETTINGS)).one()
            assert (row.user_id, row.org_id) == (inner.user_id, inner.org_id)
        restored = (await session.execute(SCOPE_SETTINGS)).one()
        with pytest.raises(ProbeError):
            async with db.transactions.use_scope(session, inner):
                raise ProbeError
        after_error = (await session.execute(SCOPE_SETTINGS)).one()
        await session.execute(sa.text("SELECT 1"))

    assert (restored.user_id, restored.org_id) == (outer.user_id, outer.org_id)
    assert (after_error.user_id, after_error.org_id) == (outer.user_id, outer.org_id)


async def test_use_scope_needs_a_write_transaction(db: DatabaseAccess) -> None:
    async with db.transactions.begin(TenancyScope(), read_only=True) as session:
        with pytest.raises(transactions.ReadOnlyScopeError):
            async with db.transactions.use_scope(session, TenancyScope(org_id=uuid.uuid4())):
                pass
