"""The public store directory a supplier sees (owner's rule, 2026-11-26)."""

import uuid
from collections.abc import Collection

from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.pagination.page import PageRequest
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts.avatars import AVATAR_URLS
from gorbusha.features.workspaces.application.store_directory import StoreDirectory
from gorbusha.features.workspaces.contracts import STORE_DIRECTORY_READER
from gorbusha.features.workspaces.contracts.batches import ACCOUNT_OWNERS
from gorbusha.features.workspaces.domain.accounts import (
    AccountKind,
    AccountStatus,
    JobTitle,
)
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
    StoreProfile,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def seed_store(
    homes: DatabaseAccess, name: str, *, city: str, status: AccountStatus, profile: str
) -> uuid.UUID:
    """One store of the RU home with its public profile."""
    user, org = uuid.uuid4(), uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, user, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"store-{org.hex[:8]}",
                name=name,
                kind=AccountKind.STORE.value,
                status=status.value,
                city=city,
                phone="+7 900 000-00-00",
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
        session.add(StoreProfile(org_id=org, profile=profile))
    return org


class Avatars:
    """Every owner has a profile photo, as the directory should show it."""

    async def avatar_urls(
        self, home: Home, user_ids: Collection[uuid.UUID]
    ) -> dict[uuid.UUID, str | None]:
        del home
        return {user_id: f"https://files.test/{user_id}.png" for user_id in user_ids}

    async def names(self, session: object, user_ids: object) -> dict[uuid.UUID, str]:
        del session, user_ids
        return {}

    async def profile(self, session: object, user_id: uuid.UUID) -> None:
        del session, user_id


def directory(homes: DatabaseAccess) -> StoreDirectory:
    """The directory over the real public function."""
    ports = PortDirectory()
    ports.install(
        [
            STORE_DIRECTORY_READER.bind(AccountDirectory()),
            ACCOUNT_OWNERS.bind(AccountDirectory()),
            AVATAR_URLS.bind(Avatars()),
        ]
    )
    return StoreDirectory(homes.transactions, ports)


async def test_the_directory_lists_every_store_and_filters_it(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    marker = uuid.uuid4().hex[:8]
    await seed_store(
        homes,
        f"Directory Alpha {marker}",
        city="Москва",
        status=AccountStatus.ACTIVE,
        profile="Розница у метро",
    )
    await seed_store(
        homes,
        f"Directory Beta {marker}",
        city="Казань",
        status=AccountStatus.PAUSED,
        profile="Оптовые закупки",
    )
    found = directory(homes)
    first = await found.page(Home.RU, PageRequest(limit=1), query=marker)
    assert first.next_cursor is not None
    assert [item.name for item in first.items] == [f"Directory Alpha {marker}"]
    assert first.items[0].status is AccountStatus.ACTIVE
    assert first.items[0].profile == "Розница у метро"
    assert first.items[0].avatar_url is not None

    second = await found.page(
        Home.RU,
        PageRequest(limit=1, cursor=first.next_cursor),
        query=marker,
    )
    assert second.next_cursor is None
    assert [item.name for item in second.items] == [f"Directory Beta {marker}"]

    paused = await found.page(
        Home.RU,
        PageRequest(limit=10),
        query=marker,
        status=AccountStatus.PAUSED,
    )
    assert [item.name for item in paused.items] == [f"Directory Beta {marker}"]

    city = await found.page(Home.RU, PageRequest(limit=10), query=marker, city="Москва")
    assert [item.name for item in city.items] == [f"Directory Alpha {marker}"]
