"""The portal role derived from account memberships (G0.2, ADR 0076)."""

import uuid
from http import HTTPStatus

import pytest

from gorbusha.core.access.accounts import AccountKind, AccountStatus, JobTitle
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.workspaces.application.portal import Portal
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


def principal(user_id: uuid.UUID) -> Principal:
    return Principal(user_id=user_id, token_version=1)


async def add_membership(
    db: DatabaseAccess, user: uuid.UUID, kind: AccountKind, *, owner: bool
) -> uuid.UUID:
    org = uuid.uuid4()
    async with db.transactions.begin(TenancyScope(user, org)) as session:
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


def portal(db: DatabaseAccess) -> Portal:
    ports = PortDirectory()
    ports.install([ACCOUNT_READER.bind(AccountDirectory())])
    return Portal(db.transactions, ports)


async def test_a_supplier_membership_opens_the_supplier_panel(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user = uuid.uuid4()
    await add_membership(db, user, AccountKind.SUPPLIER, owner=True)

    access = await portal(db).access(principal(user))

    assert access.role == "supplier"
    assert access.roles == ("supplier",)
    assert access.home == "/app/dashboard"


async def test_a_store_membership_opens_the_store_panel(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user = uuid.uuid4()
    await add_membership(db, user, AccountKind.STORE, owner=True)

    access = await portal(db).access(principal(user))

    assert access.role == "store"
    assert access.roles == ("store",)
    assert access.home == "/store/dashboard"


async def test_both_memberships_put_the_supplier_first(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user = uuid.uuid4()
    await add_membership(db, user, AccountKind.STORE, owner=True)
    await add_membership(db, user, AccountKind.SUPPLIER, owner=True)

    access = await portal(db).access(principal(user))

    assert access.roles == ("supplier", "store")
    assert access.role == "supplier"


async def test_a_person_without_accounts_gets_no_portal(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    with pytest.raises(AppError) as raised:
        await portal(db).access(principal(uuid.uuid4()))

    assert raised.value.status is HTTPStatus.FORBIDDEN
    assert raised.value.code == "no_portal_access"


async def put(db: DatabaseAccess, user: uuid.UUID, org: uuid.UUID, status: AccountStatus) -> None:
    async with db.transactions.begin(TenancyScope(user, org)) as session:
        account = await session.get(Organization, org)
        assert account is not None
        account.status = status.value


async def test_a_blocked_account_leaves_the_persons_other_account_open(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user = uuid.uuid4()
    supplier = await add_membership(db, user, AccountKind.SUPPLIER, owner=True)
    await add_membership(db, user, AccountKind.STORE, owner=True)
    await put(db, user, supplier, AccountStatus.FROZEN)

    access = await portal(db).access(principal(user))

    assert access.roles == ("store",)
    assert access.home == "/store/dashboard"


async def test_a_person_with_only_a_blocked_account_gets_account_blocked(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user = uuid.uuid4()
    org = await add_membership(db, user, AccountKind.SUPPLIER, owner=True)
    await put(db, user, org, AccountStatus.FROZEN)

    with pytest.raises(AppError) as raised:
        await portal(db).access(principal(user))

    assert raised.value.status is HTTPStatus.FORBIDDEN
    assert raised.value.code == "account_blocked"


async def test_a_store_that_has_not_paid_yet_is_told_so(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user = uuid.uuid4()
    org = await add_membership(db, user, AccountKind.STORE, owner=True)
    await put(db, user, org, AccountStatus.PENDING)

    with pytest.raises(AppError) as raised:
        await portal(db).access(principal(user))

    assert raised.value.status is HTTPStatus.FORBIDDEN
    assert raised.value.code == "account_awaiting_payment"


async def test_a_waiting_account_leaves_the_persons_other_account_open(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user = uuid.uuid4()
    waiting = await add_membership(db, user, AccountKind.STORE, owner=True)
    await add_membership(db, user, AccountKind.SUPPLIER, owner=True)
    await put(db, user, waiting, AccountStatus.PENDING)

    access = await portal(db).access(principal(user))

    assert access.roles == ("supplier",)
