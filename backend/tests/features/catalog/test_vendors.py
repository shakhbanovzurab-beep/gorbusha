"""Vendors created from the price-list form (G1.2)."""

import uuid

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.vendors import Vendors
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def seed(homes: DatabaseAccess) -> tuple[uuid.UUID, uuid.UUID]:
    user, org = uuid.uuid4(), uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, user, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"vendors-{org.hex[:8]}",
                name="Vendors",
                kind="supplier",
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
                job_title="head",
            )
        )
    return user, org


async def test_a_vendor_is_created_with_a_clean_name_and_listed(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    _, org = await seed(homes)
    vendors = Vendors(homes.transactions)

    created = await vendors.create(Home.RU, org, "  ТехноЛайн   Плюс ")

    assert created.name == "ТехноЛайн Плюс"
    assert [item.name for item in await vendors.list(Home.RU, org)] == ["ТехноЛайн Плюс"]


async def test_a_duplicate_normalized_name_is_a_conflict(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    _, org = await seed(homes)
    vendors = Vendors(homes.transactions)
    await vendors.create(Home.RU, org, "ТехноЛайн")

    with pytest.raises(AppError) as raised:
        await vendors.create(Home.RU, org, " технолайн ")

    assert raised.value.code == "vendor_exists"
