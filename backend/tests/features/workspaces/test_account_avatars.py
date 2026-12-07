"""The account's own avatar and the signed links the lists receive (G0.2)."""

import struct
import uuid
from collections.abc import Mapping

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.workspaces.application.account_avatars import AccountAvatars
from gorbusha.features.workspaces.domain.accounts import AccountKind, JobTitle
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.core.storage.adapters import slot_storage
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot
from tests.harness.shared_services import SlotBucket

PNG_HEADER = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR"
PNG_SIZE = struct.pack(">II", 64, 64) + b"\x08\x06\x00\x00\x00"
PNG = PNG_HEADER + PNG_SIZE + b"\x00" * 64


async def seed(homes: DatabaseAccess) -> tuple[uuid.UUID, uuid.UUID]:
    org, user = uuid.uuid4(), uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, user, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"avatar-{org.hex[:8]}",
                name="Avatar Account",
                kind=AccountKind.SUPPLIER.value,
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
    return org, user


async def test_the_account_avatar_is_stored_shared_and_removed(
    homes: DatabaseAccess, run_slot: RunSlot, buckets: Mapping[Home, SlotBucket]
) -> None:
    del run_slot
    org, user = await seed(homes)
    avatars = AccountAvatars(homes.transactions, {Home.RU: slot_storage(buckets[Home.RU]).objects})

    stored = await avatars.set(Home.RU, org, user, PNG)

    assert stored is not None
    assert (await avatars.urls(Home.RU, [org]))[org] == stored
    async with homes.transactions.begin(
        TenancyScope(Home.RU, user, org), read_only=True
    ) as session:
        row = await session.get(Organization, org)
    assert row is not None
    assert row.avatar_key is not None

    await avatars.clear(Home.RU, org, user)

    assert (await avatars.urls(Home.RU, [org]))[org] is None
    async with homes.transactions.begin(
        TenancyScope(Home.RU, user, org), read_only=True
    ) as session:
        row = await session.get(Organization, org)
    assert row is not None
    assert row.avatar_key is None


async def test_a_broken_image_is_refused_before_storage(
    homes: DatabaseAccess, run_slot: RunSlot, buckets: Mapping[Home, SlotBucket]
) -> None:
    del run_slot
    org, user = await seed(homes)
    avatars = AccountAvatars(homes.transactions, {Home.RU: slot_storage(buckets[Home.RU]).objects})

    with pytest.raises(AppError) as raised:
        await avatars.set(Home.RU, org, user, b"<script>alert(1)</script>")

    assert raised.value.code == "avatar_type"
