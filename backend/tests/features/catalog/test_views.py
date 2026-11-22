"""Saved catalogue views and their account data (G1.6b)."""

import uuid

import pytest

from gorbusha.core.account_data.handlers import AccountRef
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.account_data import CatalogAccountData
from gorbusha.features.catalog.application.views import SavedViewDraft, SavedViews
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def seed(homes: DatabaseAccess) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    user, org = uuid.uuid4(), uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, user, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"catalog-{org.hex[:8]}",
                name="Catalog",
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
    return user, org, uuid.uuid4()


async def test_a_view_round_trips_and_stays_personal(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user, org, other = await seed(homes)
    views = SavedViews(homes.transactions)

    created = await views.create(
        Home.RU,
        org,
        user,
        SavedViewDraft("Phones", {"categories": ["phones"], "stock": "in"}, {"sort": "price-asc"}),
    )
    mine = await views.list(Home.RU, org, user)
    theirs = await views.list(Home.RU, org, other)

    assert [item.name for item in mine] == ["Phones"]
    assert mine[0].filters == {"categories": ["phones"], "stock": "in"}
    assert mine[0].sort == {"sort": "price-asc"}
    assert theirs == ()
    assert created.id == mine[0].id


async def test_a_duplicate_name_is_a_conflict_and_delete_is_owner_only(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user, org, other = await seed(homes)
    views = SavedViews(homes.transactions)
    created = await views.create(Home.RU, org, user, SavedViewDraft("Phones", {}, {}))

    with pytest.raises(AppError) as duplicate:
        await views.create(Home.RU, org, user, SavedViewDraft("Phones", {}, {}))
    assert duplicate.value.code == "view_exists"

    with pytest.raises(AppError) as missing:
        await views.delete(Home.RU, org, other, created.id)
    assert missing.value.code == "view_not_found"

    await views.delete(Home.RU, org, user, created.id)
    assert await views.list(Home.RU, org, user) == ()


async def test_erasing_a_person_removes_their_views(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user, org, _ = await seed(homes)
    await SavedViews(homes.transactions).create(Home.RU, org, user, SavedViewDraft("Mine", {}, {}))

    await CatalogAccountData(homes.transactions, {}).erase(AccountRef(user, Home.RU))

    assert await SavedViews(homes.transactions).list(Home.RU, org, user) == ()
