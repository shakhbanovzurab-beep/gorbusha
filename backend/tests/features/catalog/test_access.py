"""The catalogue's supplier gate: a store cannot use the supplier routes (G1.3)."""

import uuid

import pytest

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.channels.http.access import require_prices
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.domain.accounts import AccountKind, JobTitle
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def seed_store(homes: DatabaseAccess) -> uuid.UUID:
    user, org = uuid.uuid4(), uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, user, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"store-{org.hex[:8]}",
                name="Store",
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
    return user


async def test_a_store_is_refused_by_the_supplier_catalogue(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user = await seed_store(homes)
    ports = PortDirectory()
    ports.install([ACCOUNT_READER.bind(AccountDirectory())])
    dependency = require_prices(homes.transactions, ports)

    with pytest.raises(AppError) as raised:
        await dependency(
            person=Principal(user_id=user, home=Home.RU, token_version=1), portal_role=None
        )

    assert raised.value.code == "supplier_only"
