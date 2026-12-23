"""The operator's account block, unblock and cash payment (G0.4, GB-D9, ADR 0123)."""

import uuid
from http import HTTPStatus

import httpx
import pytest
from fastapi import FastAPI

from gorbusha.core.access.accounts import AccountKind, AccountStatus, JobTitle
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import ADMIN_GATE
from gorbusha.features.workspaces.application.admin_accounts import AdminAccounts
from gorbusha.features.workspaces.channels.http.admin_accounts import build_admin_accounts_router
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
    db: DatabaseAccess,
    *,
    status: AccountStatus = AccountStatus.ACTIVE,
) -> tuple[uuid.UUID, uuid.UUID]:
    user, org = uuid.uuid4(), uuid.uuid4()
    async with db.transactions.begin(TenancyScope(user, org)) as session:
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


def service(db: DatabaseAccess) -> AdminAccounts:
    return AdminAccounts(db.transactions, WorkspaceAuditLog())


async def status_of(connection: Connection, org: uuid.UUID) -> str:
    value = await fetch_value(
        connection,
        "SELECT status FROM organizations WHERE id = %s",
        (org,),
    )
    assert isinstance(value, str)
    return value


async def test_block_and_unblock_write_one_audit_row_each(
    db: DatabaseAccess,
    run_slot: RunSlot,
) -> None:
    _, org = await seed(db)
    accounts = service(db)

    await accounts.block(org, "abuse")
    frozen = await status_of(run_slot.claimed.connection, org)
    await accounts.block(org, "abuse")
    await accounts.unblock(org, "appeal")
    active = await status_of(run_slot.claimed.connection, org)

    assert (frozen, active) == ("frozen", "active")
    rows = await fetch_rows(
        run_slot.claimed.connection,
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


async def test_a_confirmed_cash_payment_opens_the_waiting_account_once(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    _, org = await seed(db, status=AccountStatus.PENDING)
    accounts = service(db)

    await accounts.confirm_payment(org)
    await accounts.confirm_payment(org)

    assert await status_of(run_slot.claimed.connection, org) == "active"
    rows = await fetch_rows(
        run_slot.claimed.connection,
        "SELECT action, value FROM org_audit_events WHERE org_id = %s",
        (org,),
    )
    assert [(row["action"], row["value"]) for row in rows] == [("resumed", "payment_received")]


@pytest.mark.parametrize("status", [AccountStatus.FROZEN, AccountStatus.PAUSED])
async def test_a_payment_does_not_open_a_blocked_or_paused_account(
    db: DatabaseAccess, run_slot: RunSlot, status: AccountStatus
) -> None:
    _, org = await seed(db, status=status)

    with pytest.raises(AppError) as raised:
        await service(db).confirm_payment(org)

    assert raised.value.status is HTTPStatus.CONFLICT
    assert raised.value.code == "account_state_conflict"
    assert await status_of(run_slot.claimed.connection, org) == status.value


async def test_an_account_in_another_state_is_a_conflict(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    _, org = await seed(db, status=AccountStatus.PAUSED)

    with pytest.raises(AppError) as raised:
        await service(db).block(org, "abuse")

    assert raised.value.status is HTTPStatus.CONFLICT
    assert raised.value.code == "account_state_conflict"


async def test_an_unknown_account_is_not_found(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    with pytest.raises(AppError) as raised:
        await service(db).block(uuid.uuid4(), "abuse")

    assert raised.value.status is HTTPStatus.NOT_FOUND
    assert raised.value.code == "account_not_found"


async def test_the_admin_routes_block_and_unblock_with_a_reason(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    _, org = await seed(db)
    ports = PortDirectory()
    ports.install([ADMIN_GATE.bind(AdmittingGate())])
    app = FastAPI()
    app.include_router(build_admin_accounts_router(service(db), ports))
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
    assert await status_of(run_slot.claimed.connection, org) == "active"


async def test_the_payment_route_opens_the_account_without_a_body(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    _, org = await seed(db, status=AccountStatus.PENDING)
    ports = PortDirectory()
    ports.install([ADMIN_GATE.bind(AdmittingGate())])
    app = FastAPI()
    app.include_router(build_admin_accounts_router(service(db), ports))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="https://admin.example"
    ) as client:
        confirmed = await client.post(f"/v1/admin/accounts/{org}/payment-received")

    assert confirmed.status_code == 204
    assert await status_of(run_slot.claimed.connection, org) == "active"
