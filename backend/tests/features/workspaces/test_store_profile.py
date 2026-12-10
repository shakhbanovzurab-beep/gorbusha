"""The store card a supplier reads: settings writes and the public directory (2026-12-08)."""

import uuid
from collections.abc import Collection, Mapping
from typing import cast

import pytest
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
from gorbusha.features.workspaces.application.account_profiles import (
    StoreProfilePatch,
    SupplierProfilePatch,
)
from gorbusha.features.workspaces.application.members import Members
from gorbusha.features.workspaces.application.team import Team
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.domain.accounts import AccountKind, JobTitle
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from gorbusha.features.workspaces.infrastructure.audit_log import WorkspaceAuditLog
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
    StoreProfile,
    SupplierProfile,
)
from tests.harness.database_access import DatabaseAccess


class Profiles:
    async def profile(self, session: AsyncSession, user_id: uuid.UUID) -> AccountProfile | None:
        del session
        return AccountProfile(
            display_name="Owner", language="ru", timezone=None, email="owner@example.test"
        )

    async def names(
        self, session: AsyncSession, user_ids: Collection[uuid.UUID]
    ) -> Mapping[uuid.UUID, str]:
        del session
        return {user_id: "Owner" for user_id in user_ids}


class Outbox:
    async def add(self, session: AsyncSession, event: DomainEvent) -> None:
        del session, event


def principal(user_id: uuid.UUID) -> Principal:
    return Principal(user_id=user_id, home=Home.RU, token_version=1)


def team(homes: DatabaseAccess) -> Team:
    ports = PortDirectory()
    ports.install(
        [ACCOUNT_READER.bind(AccountDirectory()), ACCOUNT_PROFILE_READER.bind(Profiles())]
    )
    return Team(
        homes.transactions,
        ports,
        Members(homes.transactions, cast(EventOutbox, Outbox()), WorkspaceAuditLog()),
    )


async def seed_store(homes: DatabaseAccess) -> tuple[uuid.UUID, uuid.UUID]:
    owner, org = uuid.uuid4(), uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, owner, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"card-{org.hex[:8]}",
                name="Магазин",
                kind=AccountKind.STORE.value,
                created_by=owner,
            )
        )
        await session.flush()
        session.add(
            Membership(
                id=uuid.uuid4(),
                org_id=org,
                user_id=owner,
                role="owner",
                job_title=JobTitle.HEAD.value,
            )
        )
        session.add(StoreProfile(org_id=org, profile=""))
    return owner, org


async def seed_supplier(homes: DatabaseAccess) -> tuple[uuid.UUID, uuid.UUID]:
    owner, org = uuid.uuid4(), uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, owner, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"supplier-{org.hex[:8]}",
                name="Поставщик",
                kind=AccountKind.SUPPLIER.value,
                created_by=owner,
            )
        )
        await session.flush()
        session.add(
            Membership(
                id=uuid.uuid4(),
                org_id=org,
                user_id=owner,
                role="owner",
                job_title=JobTitle.HEAD.value,
            )
        )
        session.add(SupplierProfile(org_id=org))
    return owner, org


async def test_the_store_card_is_saved_and_read_back(homes: DatabaseAccess) -> None:
    owner, _ = await seed_store(homes)
    service = team(homes)

    changed = await service.change_store_profile(
        principal(owner),
        "store",
        StoreProfilePatch(
            profile="Магазин техники у метро",
            address="Москва, ТЦ Пример, павильон 12",
            contact_name="Анна Петрова",
            phone="+7 900 000-00-00",
            telegram_username="https://t.me/anna_shop",
        ),
    )

    assert changed.address == "Москва, ТЦ Пример, павильон 12"
    assert changed.contact_name == "Анна Петрова"
    assert changed.phone == "+7 900 000-00-00"
    assert changed.store is not None
    assert changed.store.profile == "Магазин техники у метро"
    assert changed.store.telegram_username == "anna_shop"


async def test_the_supplier_card_contacts_are_saved_and_read_back(
    homes: DatabaseAccess,
) -> None:
    owner, _ = await seed_supplier(homes)

    changed = await team(homes).change_supplier_profile(
        principal(owner),
        "supplier",
        SupplierProfilePatch(
            contact_name="Иван Петров",
            phone="+7 900 000-00-00",
            telegram_username="https://t.me/acme_shop",
        ),
    )

    assert changed.contact_name == "Иван Петров"
    assert changed.phone == "+7 900 000-00-00"
    assert changed.supplier is not None
    assert changed.supplier.telegram_username == "acme_shop"


async def test_a_bad_telegram_handle_is_refused(homes: DatabaseAccess) -> None:
    owner, _ = await seed_store(homes)

    with pytest.raises(AppError) as refused:
        await team(homes).change_store_profile(
            principal(owner),
            "store",
            StoreProfilePatch(
                profile="",
                address="",
                contact_name="",
                phone="",
                telegram_username="not a username!",
            ),
        )

    assert refused.value.code == "store_telegram_invalid"
