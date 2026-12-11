"""Saved catalogue views and their account data (G1.6b)."""

import uuid

import pytest

from gorbusha.core.account_data.handlers import AccountRef
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.account_data import CatalogAccountData
from gorbusha.features.catalog.application.views import SavedViewDraft, SavedViews
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.core.storage.adapters import slot_storage
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot
from tests.harness.shared_services import SlotBucket


async def seed(db: DatabaseAccess) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    user, org = uuid.uuid4(), uuid.uuid4()
    async with db.transactions.begin(TenancyScope(user, org)) as session:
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


async def test_a_view_round_trips_and_stays_personal(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    user, org, other = await seed(db)
    views = SavedViews(db.transactions)

    created = await views.create(
        org,
        user,
        SavedViewDraft("Phones", {"categories": ["phones"], "stock": "in"}, {"sort": "price-asc"}),
    )
    mine = await views.list(org, user)
    theirs = await views.list(org, other)

    assert [item.name for item in mine] == ["Phones"]
    assert mine[0].filters == {"categories": ["phones"], "stock": "in"}
    assert mine[0].sort == {"sort": "price-asc"}
    assert theirs == ()
    assert created.id == mine[0].id


async def test_a_duplicate_name_is_a_conflict_and_delete_is_owner_only(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user, org, other = await seed(db)
    views = SavedViews(db.transactions)
    created = await views.create(org, user, SavedViewDraft("Phones", {}, {}))

    with pytest.raises(AppError) as duplicate:
        await views.create(org, user, SavedViewDraft("Phones", {}, {}))
    assert duplicate.value.code == "view_exists"

    with pytest.raises(AppError) as missing:
        await views.delete(org, other, created.id)
    assert missing.value.code == "view_not_found"

    await views.delete(org, user, created.id)
    assert await views.list(org, user) == ()


async def test_erasing_a_person_removes_their_views(db: DatabaseAccess, bucket: SlotBucket) -> None:
    user, org, _ = await seed(db)
    await SavedViews(db.transactions).create(org, user, SavedViewDraft("Mine", {}, {}))

    await CatalogAccountData(db.transactions, slot_storage(bucket).objects).erase(AccountRef(user))

    assert await SavedViews(db.transactions).list(org, user) == ()
