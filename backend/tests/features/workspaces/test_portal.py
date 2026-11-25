"""The portal role derived from account memberships (G0.2, ADR 0076)."""

import uuid
from http import HTTPStatus

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.workspaces.application.portal import Portal
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.domain.accounts import AccountKind, AccountStatus, JobTitle
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


def principal(user_id: uuid.UUID, home: Home = Home.RU) -> Principal:
    return Principal(user_id=user_id, home=home, token_version=1)


async def add_membership(
    homes: DatabaseAccess, home: Home, user: uuid.UUID, kind: AccountKind, *, owner: bool
) -> uuid.UUID:
    org = uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(home, user, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"{kind.value}-{org.hex[:8]}",
                name=kind.value,
                kind=kind.value,
                created_by=user,
            )
        )
        await session.flush()
        session.add(
            Membership(
                id=uuid.uuid4(),
                org_id=org,
                user_id=user,
                role="owner" if owner else "member",
                job_title=JobTitle.HEAD.value if owner else JobTitle.SALES.value,
            )
        )
    return org


def portal(homes: DatabaseAccess) -> Portal:
    ports = PortDirectory()
    ports.install([ACCOUNT_READER.bind(AccountDirectory())])
    return Portal(homes.transactions, ports)


async def test_a_supplier_membership_opens_the_supplier_panel(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user = uuid.uuid4()
    await add_membership(homes, Home.RU, user, AccountKind.SUPPLIER, owner=True)

    access = await portal(homes).access(principal(user))

    assert access.role == "supplier"
    assert access.roles == ("supplier",)
    assert access.home == "/app/dashboard"


async def test_a_store_membership_opens_the_store_panel(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user = uuid.uuid4()
    await add_membership(homes, Home.EU, user, AccountKind.STORE, owner=True)

    access = await portal(homes).access(principal(user, Home.EU))

    assert access.role == "store"
    assert access.roles == ("store",)
    assert access.home == "/store/dashboard"


async def test_both_memberships_put_the_supplier_first(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user = uuid.uuid4()
    await add_membership(homes, Home.RU, user, AccountKind.STORE, owner=True)
    await add_membership(homes, Home.RU, user, AccountKind.SUPPLIER, owner=True)

    access = await portal(homes).access(principal(user))

    assert access.roles == ("supplier", "store")
    assert access.role == "supplier"


async def test_a_person_without_accounts_gets_no_portal(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    with pytest.raises(AppError) as raised:
        await portal(homes).access(principal(uuid.uuid4()))

    assert raised.value.status is HTTPStatus.FORBIDDEN
    assert raised.value.code == "no_portal_access"


async def freeze(homes: DatabaseAccess, home: Home, user: uuid.UUID, org: uuid.UUID) -> None:
    async with homes.transactions.begin(TenancyScope(home, user, org)) as session:
        account = await session.get(Organization, org)
        assert account is not None
        account.status = AccountStatus.FROZEN.value


async def test_a_blocked_account_leaves_the_persons_other_account_open(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user = uuid.uuid4()
    supplier = await add_membership(homes, Home.RU, user, AccountKind.SUPPLIER, owner=True)
    await add_membership(homes, Home.RU, user, AccountKind.STORE, owner=True)
    await freeze(homes, Home.RU, user, supplier)

    access = await portal(homes).access(principal(user))

    assert access.roles == ("store",)
    assert access.home == "/store/dashboard"


async def test_a_person_with_only_a_blocked_account_gets_account_blocked(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user = uuid.uuid4()
    org = await add_membership(homes, Home.RU, user, AccountKind.SUPPLIER, owner=True)
    await freeze(homes, Home.RU, user, org)

    with pytest.raises(AppError) as raised:
        await portal(homes).access(principal(user))

    assert raised.value.status is HTTPStatus.FORBIDDEN
    assert raised.value.code == "account_blocked"
