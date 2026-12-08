"""Accounts and memberships read together with their kind profiles (G0.2)."""

import uuid

from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.workspaces.domain.accounts import (
    AccountKind,
    AccountStatus,
    DirectoryStatus,
    JobTitle,
    Permission,
)
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
    StoreProfile,
    SupplierProfile,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_a_supplier_account_carries_its_profile_and_permissions(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user, org = uuid.uuid4(), uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, user, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"acme-{org.hex[:8]}",
                name="Acme",
                kind=AccountKind.SUPPLIER.value,
                legal_name="Acme LLC",
                city="Москва",
                contact_name="Анна",
                email="anna@acme.example",
                created_by=user,
            )
        )
        await session.flush()
        session.add(
            Membership(
                id=uuid.uuid4(),
                org_id=org,
                user_id=user,
                role="owner",
                job_title=JobTitle.HEAD.value,
            )
        )
        session.add(
            SupplierProfile(
                org_id=org,
                description="Электроника",
                rating=4.5,
                min_order=10_000,
                tags=["Apple", "Samsung"],
                telegram_username="acme_shop",
            )
        )

    directory = AccountDirectory()
    async with homes.transactions.begin(
        TenancyScope(Home.RU, user, org), read_only=True
    ) as session:
        memberships = await directory.memberships(session, user)
        account = await directory.account(session, org)
        briefs = await directory.accounts_of(session, [user])

    assert len(memberships) == 1
    membership = memberships[0]
    assert (membership.org_id, membership.kind, membership.job_title) == (
        org,
        AccountKind.SUPPLIER,
        JobTitle.HEAD,
    )
    assert membership.status is AccountStatus.ACTIVE
    assert membership.is_owner
    assert membership.permissions == frozenset(Permission)

    [brief] = briefs[user]
    assert (brief.account_id, brief.kind, brief.status) == (
        org,
        AccountKind.SUPPLIER,
        AccountStatus.ACTIVE,
    )
    assert (brief.name, brief.legal_name, brief.city, brief.detail) == (
        "Acme",
        "Acme LLC",
        "Москва",
        "Электроника",
    )
    assert (brief.job_title, brief.is_owner) == (JobTitle.HEAD, True)

    assert account is not None
    assert (account.kind, account.status, account.name) == (
        AccountKind.SUPPLIER,
        AccountStatus.ACTIVE,
        "Acme",
    )
    assert account.supplier is not None
    assert account.supplier.directory_status is DirectoryStatus.NEW
    assert account.supplier.min_order == 10_000
    assert account.supplier.tags == ("Apple", "Samsung")
    assert account.supplier.telegram_username == "acme_shop"
    assert account.store is None


async def test_a_store_account_has_its_own_profile(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user, org = uuid.uuid4(), uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.EU, user, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"shop-{org.hex[:8]}",
                name="Shop",
                kind=AccountKind.STORE.value,
                created_by=user,
            )
        )
        await session.flush()
        session.add(
            Membership(
                id=uuid.uuid4(),
                org_id=org,
                user_id=user,
                role="owner",
                job_title=JobTitle.HEAD.value,
            )
        )
        session.add(StoreProfile(org_id=org, profile="Розница"))

    directory = AccountDirectory()
    async with homes.transactions.begin(
        TenancyScope(Home.EU, user, org), read_only=True
    ) as session:
        account = await directory.account(session, org)
        [brief] = (await directory.accounts_of(session, [user]))[user]

    assert account is not None
    assert account.kind is AccountKind.STORE
    assert account.store is not None
    assert account.store.profile == "Розница"
    assert account.supplier is None
    assert (brief.kind, brief.detail) == (AccountKind.STORE, "Розница")
