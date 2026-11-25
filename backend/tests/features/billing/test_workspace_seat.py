"""A seat in an account covers the person's own tools (owner's decision, 2026-11-25).

A supplier's or a store's team works on the account's plan: the entry of a member carries
`WORKSPACE_SEAT` and the plan's limits, while a person without an account keeps the Free one.
"""

import uuid

from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.billing.application.entitlement_snapshots import EntitlementSnapshots
from gorbusha.features.billing.contracts import EntitlementSource
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.domain.accounts import AccountKind, JobTitle
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.features.billing.entitlement_bench import EntitlementBench
from tests.harness.run_slot import RunSlot


def snapshots_over(entitlements: EntitlementBench) -> EntitlementSnapshots:
    """The bench's snapshots with the account port bound, as the composed app has it."""
    ports = PortDirectory()
    ports.install([ACCOUNT_READER.bind(AccountDirectory())])
    return EntitlementSnapshots(
        entitlements.homes.transactions,
        entitlements.cache,
        entitlements.clock,
        ports=ports,
    )


async def test_a_member_works_on_the_account_s_plan(
    entitlements: EntitlementBench, run_slot: RunSlot
) -> None:
    del run_slot
    org, owner, member = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    async with entitlements.homes.transactions.begin(TenancyScope(Home.RU, member, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"seat-{org.hex[:8]}",
                name="Seat Co",
                kind=AccountKind.SUPPLIER.value,
                created_by=owner,
            )
        )
        await session.flush()
        session.add(
            Membership(
                id=uuid.uuid4(), org_id=org, user_id=owner, role="owner",
                job_title=JobTitle.HEAD.value,
            )
        )  # fmt: skip
        session.add(
            Membership(
                id=uuid.uuid4(), org_id=org, user_id=member, role="member",
                job_title=JobTitle.SALES.value,
            )
        )  # fmt: skip

    snapshot = await snapshots_over(entitlements).snapshot(Home.RU, member)

    assert snapshot.source is EntitlementSource.WORKSPACE_SEAT
    assert snapshot.workspace_id == org
    assert snapshot.plan_slug == "business"
    assert snapshot.limits.file_manager_gb == 100


async def test_a_person_without_an_account_stays_on_the_free_plan(
    entitlements: EntitlementBench, run_slot: RunSlot
) -> None:
    del run_slot
    snapshot = await snapshots_over(entitlements).snapshot(Home.RU, uuid.uuid4())

    assert snapshot.source is EntitlementSource.PERSONAL
    assert snapshot.plan_slug == "free"
