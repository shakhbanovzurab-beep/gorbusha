"""Roles, removal and leaving of a workspace's members (§7, §3.6 flow 3; inv-15, inv-17)."""

import uuid

import pytest
import sqlalchemy as sa

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.workspaces.domain.roles import WorkspaceRole
from tests.features.workspaces.services import (
    FixedSeats,
    audit_actions,
    created,
    join,
    services,
)
from tests.harness.connections import Connection, fetch_rows, fetch_value
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def team_with(connection: Connection, org_id: uuid.UUID, seat: uuid.UUID) -> None:
    """A team of the workspace the member is placed in."""
    team = uuid.uuid4()
    await connection.execute(
        "INSERT INTO teams (id, org_id, name, color) VALUES (%s, %s, 'Core', 'blue')",
        (team, org_id),
    )
    await connection.execute(
        "INSERT INTO team_members (team_id, membership_id, org_id) VALUES (%s, %s, %s)",
        (team, seat, org_id),
    )


async def test_roles_change_by_the_domains_rules_with_one_audit_row_each(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    found = services(db, FixedSeats(paid=0))
    owner, admin, member = (uuid.uuid4() for _ in range(3))
    workspace = await created(found, owner)
    admin_seat = await join(db, workspace.org_id, admin)
    member_seat = await join(db, workspace.org_id, member)
    as_owner = TenancyScope(owner, workspace.org_id)
    as_member = TenancyScope(member, workspace.org_id)

    await found.members.change_role(as_owner, admin_seat, WorkspaceRole.ADMIN)
    for scope, target, role in (
        (as_member, admin_seat, WorkspaceRole.MEMBER),
        (as_owner, workspace.membership_id, WorkspaceRole.ADMIN),
        (as_owner, member_seat, WorkspaceRole.OWNER),
    ):
        with pytest.raises(AppError, match="not_allowed"):
            await found.members.change_role(scope, target, role)

    actions = await audit_actions(run_slot.claimed.connection)
    assert actions.count("role_changed") == 1


async def test_a_removed_member_loses_the_workspace_at_once_and_keeps_personal(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    found, owner, member = services(db, FixedSeats(paid=0)), uuid.uuid4(), uuid.uuid4()
    workspace = await created(found, owner)
    seat = await join(db, workspace.org_id, member)
    connection = run_slot.claimed.connection
    teams = sa.text("SELECT count(*) FROM teams")
    await team_with(connection, workspace.org_id, seat)

    async with db.transactions.begin(TenancyScope(member)) as session:
        before = await session.scalar(teams)
        await found.members.remove(TenancyScope(owner, workspace.org_id), seat)
        after = await session.scalar(teams)
        own = await session.scalar(sa.text("SELECT count(*) FROM memberships"))

    assert (before, after) == (1, 0)
    # Свои членства человек видит и после удаления: экспорт, перенос, Personal.
    assert own == 1
    assert await fetch_value(connection, "SELECT count(*) FROM team_members") == 0
    events = await fetch_rows(
        connection,
        "SELECT payload FROM outbox_messages WHERE event_type = 'workspaces.member.removed'",
    )
    assert events[0]["payload"]["successor_user_id"] == str(owner)


async def test_the_owner_hands_over_before_leaving_and_a_member_just_leaves(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    found, owner, member = services(db, FixedSeats(paid=0)), uuid.uuid4(), uuid.uuid4()
    workspace = await created(found, owner)
    await join(db, workspace.org_id, member)

    with pytest.raises(AppError, match="owner_cannot_leave"):
        await found.members.leave(TenancyScope(owner, workspace.org_id))
    await found.members.leave(TenancyScope(member, workspace.org_id))
    with pytest.raises(AppError, match="workspace_not_found"):
        await found.members.leave(TenancyScope(member, workspace.org_id))

    actions = await audit_actions(run_slot.claimed.connection)
    assert actions == ["workspace_created", "member_left"]
