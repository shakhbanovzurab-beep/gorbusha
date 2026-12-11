"""The account access policy: the account's rows, personal rows only to their owner (G0.3)."""

import uuid

import pytest
import sqlalchemy as sa

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.workspaces.application.account_policy import AccountAccessPolicy
from gorbusha.features.workspaces.contracts import AccessChange, AccessLevel, Viewer
from tests.features.workspaces.probe_resources import NOTES
from tests.harness.connections import fetch_value
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot
from tests.support.isolation import Canon, canonical_world, write_world


def expected_rows(canon: Canon, org_id: uuid.UUID, user_id: uuid.UUID) -> set[uuid.UUID]:
    return {
        row.id
        for row in canon.world.rows
        if row.kind == "meeting"
        and (row.org_id == org_id or (row.org_id is None and row.owner == user_id))
    }


async def visible(db: DatabaseAccess, org_id: uuid.UUID, user_id: uuid.UUID) -> set[uuid.UUID]:
    policy = AccountAccessPolicy()
    async with db.transactions.begin(TenancyScope(user_id, org_id), read_only=True) as session:
        query = sa.select(NOTES.table.c.id).where(
            policy.readable(NOTES, Viewer(user_id, account_id=org_id))
        )
        return set(await session.scalars(query))


async def test_a_member_reads_every_row_of_their_account_and_no_other(
    db: DatabaseAccess, probe_resources: None, run_slot: RunSlot
) -> None:
    canon = canonical_world("meeting")
    await write_world(run_slot.claimed.connection, NOTES, canon.world)
    org_a, org_b = canon.workspaces["a"], canon.workspaces["b"]
    bob, frank = canon.people["bob"], canon.people["frank"]

    a_rows = await visible(db, org_a, bob)
    b_rows = await visible(db, org_b, frank)

    assert a_rows == expected_rows(canon, org_a, bob)
    assert b_rows == expected_rows(canon, org_b, frank)
    assert a_rows.isdisjoint(b_rows)


async def test_a_personal_row_opens_only_to_its_owner(
    db: DatabaseAccess, probe_resources: None, run_slot: RunSlot
) -> None:
    canon = canonical_world("meeting")
    await write_world(run_slot.claimed.connection, NOTES, canon.world)
    org_a = canon.workspaces["a"]
    bob, carol = canon.people["bob"], canon.people["carol"]
    personal = [row for row in canon.world.rows if row.kind == "meeting" and row.org_id is None]

    own = {row.id for row in personal if row.owner == bob}
    assert await visible(db, org_a, bob) & {row.id for row in personal} == own
    assert not (await visible(db, org_a, carol) & own)


async def test_sharing_is_not_supported(
    db: DatabaseAccess, probe_resources: None, run_slot: RunSlot
) -> None:
    del run_slot
    policy = AccountAccessPolicy()
    change = AccessChange(
        resource=NOTES,
        resource_id=uuid.uuid4(),
        org_id=uuid.uuid4(),
        level=AccessLevel.ORGANIZATION,
        grantees=frozenset(),
        actor=Viewer(uuid.uuid4()),
    )
    async with db.transactions.begin(TenancyScope()) as session:
        with pytest.raises(AppError) as raised:
            await policy.set_access(session, change)
    assert raised.value.code == "sharing_not_supported"


async def test_a_member_of_both_accounts_reads_only_the_current_one(
    db: DatabaseAccess, probe_resources: None, run_slot: RunSlot
) -> None:
    canon = canonical_world("meeting")
    await write_world(run_slot.claimed.connection, NOTES, canon.world)
    org_a, org_b = canon.workspaces["a"], canon.workspaces["b"]
    carol = canon.people["carol"]
    rows = [
        row for row in canon.world.rows if row.kind == "meeting" and row.org_id in {org_a, org_b}
    ]
    policy = AccountAccessPolicy()

    async with db.transactions.begin(TenancyScope(carol, org_a), read_only=True) as session:
        allowed = await policy.filter_readable(
            session, NOTES, {row.id for row in rows}, Viewer(carol, account_id=org_a)
        )

    assert allowed == {row.id for row in rows if row.org_id == org_a}


async def test_a_row_of_another_account_is_not_manageable(
    db: DatabaseAccess, probe_resources: None, run_slot: RunSlot
) -> None:
    canon = canonical_world("meeting")
    connection = run_slot.claimed.connection
    await write_world(connection, NOTES, canon.world)
    org_a, org_b = canon.workspaces["a"], canon.workspaces["b"]
    carol = canon.people["carol"]
    target = next(
        row
        for row in canon.world.rows
        if row.kind == "meeting" and row.org_id == org_b and row.access != "owner"
    )
    policy = AccountAccessPolicy()

    async with db.transactions.begin(TenancyScope(carol, org_a)) as session:
        changed = await session.execute(
            sa.update(NOTES.table)
            .where(
                NOTES.table.c.id == target.id,
                policy.manageable(NOTES, Viewer(carol, account_id=org_a)),
            )
            .values(access="owner")
            .returning(NOTES.table.c.id)
        )
        assert changed.first() is None

    stored = await fetch_value(
        connection,
        "SELECT access FROM probe_meetings WHERE id = %s",
        (target.id,),
    )
    assert stored == target.access
