"""The operator's account block and unblock (G0.4, GB-D9)."""

import uuid
from http import HTTPStatus

import httpx
import pytest
from fastapi import FastAPI

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import ADMIN_GATE
from gorbusha.features.workspaces.application.admin_accounts import AdminAccounts
from gorbusha.features.workspaces.channels.http.admin_accounts import build_admin_accounts_router
from gorbusha.features.workspaces.domain.accounts import AccountKind, AccountStatus, JobTitle
from gorbusha.features.workspaces.infrastructure.audit_log import WorkspaceAuditLog
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.harness.connections import Connection, fetch_rows, fetch_value
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


class AdmittingGate:
    async def admitted(self, cookie: str | None) -> bool:
        del cookie
        return True


async def seed(
    homes: DatabaseAccess,
    home: Home,
    *,
    status: AccountStatus = AccountStatus.ACTIVE,
) -> tuple[uuid.UUID, uuid.UUID]:
    user, org = uuid.uuid4(), uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(home, user, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"account-{org.hex[:8]}",
                name="Account",
                kind=AccountKind.SUPPLIER.value,
                status=status.value,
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
    return user, org


def service(homes: DatabaseAccess) -> AdminAccounts:
    return AdminAccounts(homes.transactions, WorkspaceAuditLog())


async def status_of(connection: Connection, org: uuid.UUID) -> str:
    value = await fetch_value(
        connection,
        "SELECT status FROM organizations WHERE id = %s",
        (org,),
    )
    assert isinstance(value, str)
    return value


@pytest.mark.parametrize("home", list(Home))
async def test_block_and_unblock_find_the_home_and_write_one_audit_row_each(
    homes: DatabaseAccess, run_slot: RunSlot, home: Home
) -> None:
    _, org = await seed(homes, home)
    accounts = service(homes)

    await accounts.block(org, "abuse")
    frozen = await status_of(run_slot.claimed.connections[home], org)
    await accounts.block(org, "abuse")
    await accounts.unblock(org, "appeal")
    active = await status_of(run_slot.claimed.connections[home], org)

    assert (frozen, active) == ("frozen", "active")
    rows = await fetch_rows(
        run_slot.claimed.connections[home],
        "SELECT action, actor_membership_id, target_kind, target_id, value "
        "FROM org_audit_events WHERE org_id = %s ORDER BY created_at",
        (org,),
    )
    assert [(row["action"], row["value"]) for row in rows] == [
        ("account_blocked", "abuse"),
        ("account_unblocked", "appeal"),
    ]
    assert {row["actor_membership_id"] for row in rows} == {None}
    assert {(row["target_kind"], row["target_id"]) for row in rows} == {("account", org)}


async def test_an_account_in_another_state_is_a_conflict(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    _, org = await seed(homes, Home.RU, status=AccountStatus.PAUSED)

    with pytest.raises(AppError) as raised:
        await service(homes).block(org, "abuse")

    assert raised.value.status is HTTPStatus.CONFLICT
    assert raised.value.code == "account_state_conflict"


async def test_an_unknown_account_is_not_found(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    with pytest.raises(AppError) as raised:
        await service(homes).block(uuid.uuid4(), "abuse")

    assert raised.value.status is HTTPStatus.NOT_FOUND
    assert raised.value.code == "account_not_found"


async def test_the_admin_routes_block_and_unblock_with_a_reason(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    _, org = await seed(homes, Home.RU)
    ports = PortDirectory()
    ports.install([ADMIN_GATE.bind(AdmittingGate())])
    app = FastAPI()
    app.include_router(build_admin_accounts_router(service(homes), ports))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="https://admin.example"
    ) as client:
        blocked = await client.post(
            f"/v1/admin/accounts/{org}/block", json={"reason_code": "abuse"}
        )
        unblocked = await client.post(
            f"/v1/admin/accounts/{org}/unblock", json={"reason_code": "appeal"}
        )
        invalid = await client.post(f"/v1/admin/accounts/{org}/block", json={"reason_code": "BAD"})

    assert (blocked.status_code, unblocked.status_code) == (204, 204)
    assert invalid.status_code == 422
    assert await status_of(run_slot.claimed.connections[Home.RU], org) == "active"
