"""The account policy against the rules: the kit, random worlds, narrowing, the batch re-check."""

import uuid

import pytest
import sqlalchemy as sa
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from gorbusha.core.access.shareable import ShareableResource
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.workspaces.application.account_policy import AccountAccessPolicy
from gorbusha.features.workspaces.contracts import Viewer
from tests.features.workspaces.probe_resources import FILES, NOTES
from tests.features.workspaces.random_worlds import worlds
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot
from tests.support.access_model import readable
from tests.support.isolation import assert_isolated, canonical_world, write_world

RESOURCES = {"meeting": NOTES, "file": FILES}
POLICY = AccountAccessPolicy()
POLICY_PROPERTY = settings(
    max_examples=60,
    deadline=None,
    # Каждый пример пишет мир с новыми id; фикстура db очищает таблицы после теста.
    suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow],
)


async def seen(
    db: DatabaseAccess, resource: ShareableResource, viewer: Viewer, *, manage: bool = False
) -> set[uuid.UUID]:
    """What the policy's predicate returns to the viewer, under the application role and RLS."""
    predicate = (POLICY.manageable if manage else POLICY.readable)(resource, viewer)
    async with db.transactions.begin(TenancyScope(viewer.user_id), read_only=True) as session:
        return set(await session.scalars(sa.select(resource.table.c.id).where(predicate)))


@pytest.mark.parametrize("kind", ["meeting", "file"])
async def test_the_kit_holds_for_both_share_kinds(
    db: DatabaseAccess, probe_resources: None, run_slot: RunSlot, kind: str
) -> None:
    resource = RESOURCES[kind]

    async def path(viewer: Viewer) -> set[uuid.UUID]:
        return await seen(db, resource, viewer)

    await assert_isolated(run_slot.claimed.connection, resource, path)


@POLICY_PROPERTY
@given(data=st.data(), kind=st.sampled_from(["meeting", "file"]))
async def test_the_policy_agrees_with_the_rules_on_random_worlds(
    db: DatabaseAccess, probe_resources: None, run_slot: RunSlot, data: st.DataObject, kind: str
) -> None:
    world, people = data.draw(worlds(kind))
    resource = RESOURCES[kind]
    await write_world(run_slot.claimed.connection, resource, world)

    for person in people:
        allowed = readable(world, kind, person)
        assert await seen(db, resource, Viewer(person)) == allowed
        assert await seen(db, resource, Viewer(person), manage=True) == allowed
        for org in world.workspaces:
            narrowed = await seen(db, resource, Viewer(person, within=org.id))
            assert narrowed == readable(world, kind, person, within=org.id)


async def test_a_screen_of_one_account_narrows_to_its_rows(
    db: DatabaseAccess, probe_resources: None, run_slot: RunSlot
) -> None:
    canon = canonical_world("meeting")
    await write_world(run_slot.claimed.connection, NOTES, canon.world)
    carol, org_b = canon.people["carol"], canon.workspaces["b"]

    everywhere = await seen(db, NOTES, Viewer(carol))
    in_b = await seen(db, NOTES, Viewer(carol, within=org_b))

    assert in_b == {row.id for row in canon.world.rows if row.org_id == org_b}
    assert in_b < everywhere


async def test_hits_of_an_account_the_person_left_are_dropped_by_the_batch_check(
    db: DatabaseAccess, probe_resources: None, run_slot: RunSlot
) -> None:
    canon = canonical_world("file")
    connection = run_slot.claimed.connection
    await write_world(connection, FILES, canon.world)
    carol = Viewer(canon.people["carol"])
    org_a, org_b = canon.workspaces["a"], canon.workspaces["b"]
    candidates = {row.id for row in canon.world.rows}

    async with db.transactions.begin(TenancyScope(carol.user_id)) as session:
        before = await POLICY.filter_readable(session, FILES, candidates, carol)
    await connection.execute(
        "UPDATE memberships SET state = 'removed', removed_at = now(), removal_reason = 'left'"
        " WHERE id = %s",
        (canon.seats["carol", org_a],),
    )
    async with db.transactions.begin(TenancyScope(carol.user_id)) as session:
        after = await POLICY.filter_readable(session, FILES, candidates, carol)
        nothing = await POLICY.filter_readable(session, FILES, [], carol)

    assert before == readable(canon.world, "file", carol.user_id)
    assert after == {
        row.id
        for row in canon.world.rows
        if row.org_id == org_b or (row.org_id is None and row.owner == carol.user_id)
    }
    assert nothing == frozenset()
