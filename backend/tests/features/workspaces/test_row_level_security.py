"""Row-level security of workspaces' tables: the second line behind the access policy (ADR 0053).

A person reads the rows of every workspace they are an active member of and writes only
into the transaction's workspace; the sweep role reads every tenant's rows and only in a
workers or scheduler process; the audit log only grows; a workspace always keeps an owner.
"""

import json
import uuid
from datetime import timedelta

import pytest
import sqlalchemy as sa
from sqlalchemy import exc

from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.db.engines import DatabaseProfile
from gorbusha.core.db.transactions import SweepNotAllowedError
from gorbusha.core.kernel.tenancy import TenancyScope
from tests.features.workspaces.rls_world import World, build_world, slug_of
from tests.harness.connections import fetch_value
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_url,
)
from tests.harness.run_slot import RunSlot

TEAMS = sa.text("SELECT name FROM teams")
ORGANIZATIONS = sa.text("SELECT slug FROM organizations")
OWNER_RULE = "workspace_keeps_an_owner"


def violated_constraint(error: exc.IntegrityError) -> str | None:
    """The constraint PostgreSQL names in the error's diagnostics."""
    diagnostics = getattr(error.orig, "diag", None)
    return getattr(diagnostics, "constraint_name", None)


async def world_in(run_slot: RunSlot) -> World:
    return await build_world(run_slot.claimed.connection)


async def names(access: DatabaseAccess, scope: TenancyScope, query: sa.TextClause) -> set[str]:
    async with access.transactions.begin(scope, read_only=True) as session:
        return set((await session.execute(query)).scalars())


async def test_a_person_reads_every_workspace_they_belong_to_and_no_other(
    db: DatabaseAccess,
    run_slot: RunSlot,
) -> None:
    world = await world_in(run_slot)
    mine = {slug_of(world.org_a), slug_of(world.org_b)}

    seen_teams = await names(db, TenancyScope(world.person), TEAMS)
    seen_workspaces = await names(db, TenancyScope(world.person), ORGANIZATIONS)
    seen_by_nobody = await names(db, TenancyScope(uuid.uuid4()), TEAMS)

    assert seen_teams == mine
    assert seen_workspaces == mine
    assert seen_by_nobody == set()


async def test_a_removed_membership_hides_the_workspace_from_the_next_statement(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    connection = run_slot.claimed.connection
    world = await build_world(connection)

    async with db.transactions.begin(TenancyScope(world.person)) as session:
        before = set((await session.execute(TEAMS)).scalars())
        await connection.execute(
            "UPDATE memberships SET state = 'removed', removed_at = now(), "
            "removal_reason = 'removed_by_admin' WHERE id = %s",
            (world.membership_b,),
        )
        after = set((await session.execute(TEAMS)).scalars())

    assert slug_of(world.org_b) in before
    assert after == {slug_of(world.org_a)}


async def test_a_hidden_membership_reads_nothing_of_its_workspace(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    connection = run_slot.claimed.connection
    world = await build_world(connection)
    await connection.execute(
        "UPDATE memberships SET state = 'hidden' WHERE id = %s", (world.membership_b,)
    )

    assert await names(db, TenancyScope(world.person), TEAMS) == {slug_of(world.org_a)}


async def test_rows_are_written_only_into_the_transactions_workspace(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    world = await world_in(run_slot)
    insert = sa.text("INSERT INTO teams (id, org_id, name, color) VALUES (:id, :org, 'x', 'sky')")

    async with db.transactions.begin(TenancyScope(world.person, world.org_a)) as tx:
        await tx.execute(insert, {"id": uuid.uuid4(), "org": world.org_a})
    for scope, org in (
        (TenancyScope(world.person, world.org_a), world.org_b),
        (TenancyScope(world.person), world.org_a),
    ):
        with pytest.raises(exc.ProgrammingError, match="row-level security"):
            async with db.transactions.begin(scope) as session:
                await session.execute(insert, {"id": uuid.uuid4(), "org": org})


async def test_the_sweep_role_reads_every_tenant_and_writes_nothing(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    world = await world_in(run_slot)
    workers = ProcessShape(role=ProcessRole.WORKERS)

    async with open_database_access(slot_url(run_slot), workers) as access:
        await access.gate.verify_at_start()
        async with access.transactions.begin(TenancyScope(), sweep=True) as session:
            seen = set((await session.execute(TEAMS)).scalars())
        with pytest.raises(exc.ProgrammingError, match="permission denied"):
            async with access.transactions.begin(TenancyScope(), sweep=True) as session:
                await session.execute(sa.text("DELETE FROM teams"))

    assert seen == {slug_of(world.org_a), slug_of(world.org_b), slug_of(world.org_c)}


async def test_a_request_process_cannot_open_a_sweep(db: DatabaseAccess) -> None:
    with pytest.raises(SweepNotAllowedError):
        async with db.transactions.begin(TenancyScope(), sweep=True):
            pass


async def test_the_agent_command_sweeps_only_to_read(run_slot: RunSlot) -> None:
    engineer = ProcessShape(role=ProcessRole.AGENT)

    async with open_database_access(slot_url(run_slot), engineer) as access:
        await access.gate.verify_at_start()
        async with access.transactions.begin(TenancyScope(), read_only=True, sweep=True) as session:
            seen = await session.scalar(sa.text("SELECT count(*) FROM teams"))
        with pytest.raises(SweepNotAllowedError):
            async with access.transactions.begin(TenancyScope(), sweep=True):
                pass

    assert seen is not None


async def test_the_audit_log_only_grows(db: DatabaseAccess, run_slot: RunSlot) -> None:
    world = await world_in(run_slot)
    scope = TenancyScope(world.person, world.org_a)

    async with db.transactions.begin(scope) as session:
        await session.execute(
            sa.text(
                "INSERT INTO org_audit_events (id, created_at, org_id, action, target_kind) "
                "VALUES (:id, now(), :org, 'settings_changed', 'workspace')"
            ),
            {"id": uuid.uuid4(), "org": world.org_a},
        )
    for statement in ("UPDATE org_audit_events SET value = 'x'", "DELETE FROM org_audit_events"):
        with pytest.raises(exc.ProgrammingError, match="permission denied"):
            async with db.transactions.begin(scope) as session:
                await session.execute(sa.text(statement))

    count = await fetch_value(run_slot.claimed.connection, "SELECT count(*) FROM org_audit_events")
    assert count == 1


async def test_the_only_owner_cannot_step_down_but_may_be_hidden(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    world = await world_in(run_slot)
    scope = TenancyScope(world.person, world.org_a)
    set_role = sa.text("UPDATE memberships SET role = 'admin' WHERE id = :id")
    hide = sa.text("UPDATE memberships SET state = 'hidden' WHERE id = :id")

    with pytest.raises(exc.IntegrityError) as refused:
        async with db.transactions.begin(scope) as session:
            await session.execute(set_role, {"id": world.membership_a})
    assert violated_constraint(refused.value) == OWNER_RULE
    async with db.transactions.begin(scope) as session:
        await session.execute(hide, {"id": world.membership_a})

    state = await fetch_value(
        run_slot.claimed.connection,
        "SELECT state FROM memberships WHERE id = %s",
        (world.membership_a,),
    )
    assert state == "hidden"


async def test_a_workspace_cannot_be_created_without_its_owner(db: DatabaseAccess) -> None:
    org = uuid.uuid4()
    scope = TenancyScope(uuid.uuid4(), org)

    with pytest.raises(exc.IntegrityError) as refused:
        async with db.transactions.begin(scope) as session:
            await session.execute(
                sa.text(
                    "INSERT INTO organizations (id, slug, name, created_by) "
                    "VALUES (:id, 'lonely', 'Lonely', :by)"
                ),
                {"id": org, "by": scope.user_id},
            )
    assert violated_constraint(refused.value) == OWNER_RULE


async def test_the_domain_directory_exists(run_slot: RunSlot) -> None:
    query = "SELECT to_regclass('public.directory_domains') IS NOT NULL"

    assert await fetch_value(run_slot.claimed.connection, query) is True


async def test_the_sweep_role_ends_with_its_transaction_on_a_reused_connection(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    await world_in(run_slot)
    # Один пул на одно соединение: следующая транзакция идёт по тому же соединению PgBouncer.
    single = DatabaseProfile(pool_size=1, statement_timeout=timedelta(seconds=10), sweeps=True)
    shape = ProcessShape(role=ProcessRole.WORKERS, profile=single)

    async with open_database_access(slot_url(run_slot), shape) as access:
        await access.gate.verify_at_start()
        async with access.transactions.begin(TenancyScope(), sweep=True) as session:
            swept = set((await session.execute(TEAMS)).scalars())
        async with access.transactions.begin(TenancyScope()) as session:
            after = set((await session.execute(TEAMS)).scalars())
            role = (await session.execute(sa.text("SELECT current_user"))).scalar_one()

    assert len(swept) == 3
    assert after == set()
    assert role != "gorbusha_sweeper"


async def test_the_membership_list_is_computed_once_per_statement(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    world = await world_in(run_slot)

    async with db.transactions.begin(TenancyScope(world.person)) as session:
        plan = await session.scalar(
            sa.text("EXPLAIN (FORMAT JSON, VERBOSE) SELECT name FROM teams")
        )

    rendered = json.dumps(plan)
    # Некоррелированный подзапрос политики — InitPlan: один вызов на оператор, не на строку.
    assert "InitPlan" in rendered
    assert "app_member_org_ids" in rendered


async def test_account_functions_mirror_the_workspace_functions(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    world = await world_in(run_slot)
    scope = TenancyScope(world.person, world.org_a)

    async with db.transactions.begin(scope, read_only=True) as session:
        account, org, member_accounts, member_orgs = (
            await session.execute(
                sa.text(
                    "SELECT app_account_id(), app_org_id(), "
                    "app_member_account_ids(), app_member_org_ids()"
                )
            )
        ).one()

    assert account == org == world.org_a
    assert member_accounts == member_orgs
    assert world.org_a in member_accounts
