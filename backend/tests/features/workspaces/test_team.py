"""The current account and its team (G0.5)."""

import uuid
from collections.abc import Collection, Mapping
from typing import cast

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.domain_event import DomainEvent
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import (
    ACCOUNT_PROFILE_READER,
    AccountProfile,
    Principal,
)
from gorbusha.features.workspaces.application.members import Members
from gorbusha.features.workspaces.application.team import Team
from gorbusha.features.workspaces.channels.http.access import require
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.domain.accounts import AccountKind, JobTitle, Permission
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from gorbusha.features.workspaces.infrastructure.audit_log import WorkspaceAuditLog
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
    SupplierProfile,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


class Profiles:
    async def profile(self, session: AsyncSession, user_id: uuid.UUID) -> AccountProfile | None:
        del session
        return AccountProfile(
            display_name=f"User {user_id.hex[:6]}",
            language="ru",
            timezone=None,
            email=f"{user_id.hex[:6]}@example.test",
        )

    async def names(
        self, session: AsyncSession, user_ids: Collection[uuid.UUID]
    ) -> Mapping[uuid.UUID, str]:
        del session
        return {user_id: f"User {user_id.hex[:6]}" for user_id in user_ids}


class Outbox:
    async def add(self, session: AsyncSession, event: DomainEvent) -> None:
        del session, event


def principal(user_id: uuid.UUID) -> Principal:
    return Principal(user_id=user_id, home=Home.RU, token_version=1)


def services(homes: DatabaseAccess) -> Team:
    ports = PortDirectory()
    ports.install(
        [
            ACCOUNT_READER.bind(AccountDirectory()),
            ACCOUNT_PROFILE_READER.bind(Profiles()),
        ]
    )
    members = Members(homes.transactions, cast(EventOutbox, Outbox()), WorkspaceAuditLog())
    return Team(homes.transactions, ports, members)


async def seed(
    homes: DatabaseAccess, owner: uuid.UUID, buyer: uuid.UUID
) -> tuple[uuid.UUID, uuid.UUID]:
    org = uuid.uuid4()
    owner_membership = uuid.uuid4()
    buyer_membership = uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, owner, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"team-{org.hex[:8]}",
                name="Team",
                kind=AccountKind.SUPPLIER.value,
                created_by=owner,
            )
        )
        await session.flush()
        session.add(
            Membership(
                id=owner_membership,
                org_id=org,
                user_id=owner,
                role="owner",
                job_title=JobTitle.HEAD.value,
            )
        )
        session.add(
            Membership(
                id=buyer_membership,
                org_id=org,
                user_id=buyer,
                role="member",
                job_title=JobTitle.SALES.value,
            )
        )
    return owner_membership, buyer_membership


async def test_the_team_lists_active_members_and_positions(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    owner, buyer = uuid.uuid4(), uuid.uuid4()
    _, buyer_membership = await seed(homes, owner, buyer)

    facts = await services(homes).read(principal(owner), "supplier")

    assert facts.account.kind is AccountKind.SUPPLIER
    assert [(item.user_id, item.job_title, item.is_owner) for item in facts.members] == [
        (owner, JobTitle.HEAD, True),
        (buyer, JobTitle.SALES, False),
    ]
    assert [title for title, _ in facts.positions] == list(JobTitle)
    assert next(item for item in facts.members if item.user_id == buyer).membership_id == (
        buyer_membership
    )


async def test_the_head_changes_a_job_title_but_not_their_own(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    owner, buyer = uuid.uuid4(), uuid.uuid4()
    owner_membership, buyer_membership = await seed(homes, owner, buyer)
    team = services(homes)

    await team.change_title(principal(owner), None, buyer_membership, JobTitle.HEAD)
    facts = await team.read(principal(owner), None)
    assert next(item for item in facts.members if item.user_id == buyer).job_title is JobTitle.HEAD

    with pytest.raises(AppError) as own:
        await team.change_title(principal(owner), None, owner_membership, JobTitle.SALES)
    assert own.value.code == "own_position_locked"


async def test_a_member_is_removed_and_no_longer_listed(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    owner, buyer = uuid.uuid4(), uuid.uuid4()
    _, buyer_membership = await seed(homes, owner, buyer)
    team = services(homes)

    await team.remove(principal(owner), None, buyer_membership)
    facts = await team.read(principal(owner), None)

    assert [item.user_id for item in facts.members] == [owner]


async def test_the_owner_hands_the_account_to_an_active_member(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    owner, buyer = uuid.uuid4(), uuid.uuid4()
    owner_membership, buyer_membership = await seed(homes, owner, buyer)
    team = services(homes)

    await team.transfer_ownership(principal(owner), None, buyer_membership)

    facts = await team.read(principal(buyer), None)
    by_user = {item.user_id: item for item in facts.members}
    assert by_user[buyer].is_owner
    assert by_user[buyer].job_title is JobTitle.HEAD
    assert not by_user[owner].is_owner
    assert by_user[owner].job_title is JobTitle.HEAD
    assert owner_membership != buyer_membership


async def test_the_permission_dependency_hands_the_slice_the_account(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    owner, buyer = uuid.uuid4(), uuid.uuid4()
    await seed(homes, owner, buyer)
    team = services(homes)
    membership = await team.current(principal(owner), None)
    dependency = require(Permission.TEAM, team, PortDirectory())

    viewer = await dependency(person=principal(owner), portal_role=None)
    assert viewer.account_id == membership.org_id
    assert viewer.permissions == membership.permissions

    with pytest.raises(AppError) as denied:
        await dependency(person=principal(buyer), portal_role=None)
    assert denied.value.code == "forbidden"


async def test_a_blocked_account_is_refused_by_the_team(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    owner, buyer = uuid.uuid4(), uuid.uuid4()
    await seed(homes, owner, buyer)
    team = services(homes)
    membership = await team.current(principal(owner), None)
    async with homes.transactions.begin(TenancyScope(Home.RU, owner, membership.org_id)) as session:
        account = await session.get(Organization, membership.org_id)
        assert account is not None
        account.status = "frozen"

    with pytest.raises(AppError) as raised:
        await team.read(principal(owner), None)

    assert raised.value.code == "account_blocked"


async def test_the_head_edits_a_member_s_rights(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    owner, buyer = uuid.uuid4(), uuid.uuid4()
    _, buyer_membership = await seed(homes, owner, buyer)
    team = services(homes)

    await team.change_title(
        principal(owner), None, buyer_membership, JobTitle.SALES, [Permission.CABINET]
    )
    facts = await team.read(principal(owner), None)
    edited = next(item for item in facts.members if item.user_id == buyer)
    assert edited.permissions == frozenset({Permission.CABINET})

    await team.change_title(principal(owner), None, buyer_membership, JobTitle.SALES)
    facts = await team.read(principal(owner), None)
    default = next(item for item in facts.members if item.user_id == buyer)
    assert default.permissions == frozenset(
        {Permission.CABINET, Permission.PRICES, Permission.ORDERS}
    )


async def test_the_supplier_head_sets_the_minimum_order(homes: DatabaseAccess) -> None:
    owner, buyer = uuid.uuid4(), uuid.uuid4()
    owner_membership, _ = await seed(homes, owner, buyer)
    async with homes.transactions.begin(TenancyScope(Home.RU, owner), read_only=True) as session:
        org = await session.scalar(
            select(Membership.org_id).where(Membership.id == owner_membership)
        )
    assert org is not None
    account = await services(homes).change_min_order(principal(owner), None, 50_000)
    assert account.supplier is not None
    assert account.supplier.min_order == 50_000
    async with homes.transactions.begin(
        TenancyScope(Home.RU, owner, org), read_only=True
    ) as session:
        assert (await session.get(SupplierProfile, org)).min_order == 50_000  # type: ignore[union-attr]


async def test_tool_modules_are_shared_by_the_account(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    owner, buyer = uuid.uuid4(), uuid.uuid4()
    await seed(homes, owner, buyer)
    team = services(homes)

    initial = await team.tool_modules(principal(owner), "supplier")
    saved = await team.set_tool_modules(principal(owner), "supplier", {"mail": False})
    read = await team.tool_modules(principal(buyer), "supplier")

    assert all(initial.values())
    assert saved["mail"] is False
    assert saved["calendar"] is True
    assert read["mail"] is False


async def test_a_member_renames_the_account_for_every_screen(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    owner, buyer = uuid.uuid4(), uuid.uuid4()
    await seed(homes, owner, buyer)
    team = services(homes)

    changed = await team.change_name(principal(buyer), "supplier", "Новое имя")
    facts = await team.read(principal(owner), "supplier")

    assert changed.name == "Новое имя"
    assert facts.account.name == "Новое имя"
