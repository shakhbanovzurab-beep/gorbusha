"""Creating, suspending and resuming a workspace (§3.6; ADR 0053 point 7)."""

import uuid
from typing import ClassVar

import pytest

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts.account_opening import MailboxOutcome
from gorbusha.features.workspaces.application.lifecycle import Lifecycle
from gorbusha.features.workspaces.contracts import SEAT_ALLOWANCE, AccountKind
from gorbusha.features.workspaces.contracts.events import SuspensionSource
from gorbusha.features.workspaces.contracts.mailboxes import (
    MAILBOX_PROVISIONER,
    MailboxProvisioner,
    MailboxRequest,
)
from gorbusha.features.workspaces.infrastructure.audit_log import WorkspaceAuditLog
from gorbusha.features.workspaces.module import WORKSPACES
from tests.features.workspaces.services import (
    FixedSeats,
    audit_actions,
    created,
    event_types,
    services,
)
from tests.harness.connections import fetch_rows, fetch_value
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_a_person_creates_a_workspace_they_own_with_billings_trial(
    db: DatabaseAccess,
    run_slot: RunSlot,
) -> None:
    seats = FixedSeats(paid=0)
    owner = uuid.uuid4()
    connection = run_slot.claimed.connection

    workspace = await created(services(db, seats), owner, "Моя Компания")

    members = await fetch_rows(connection, "SELECT user_id, role, state FROM memberships")
    assert workspace.slug == "моя-компания"
    assert [dict(m) for m in members] == [{"user_id": owner, "role": "owner", "state": "active"}]
    assert seats.trials == [(workspace.org_id, 5)]
    assert await audit_actions(connection) == ["workspace_created"]
    assert await event_types(connection) == [
        "workspaces.workspace.created",
        "workspaces.member.joined",
    ]


async def test_no_workspace_is_created_before_billing_sells_seats(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    with pytest.raises(AppError, match="seats_unavailable"):
        await created(services(db, None), uuid.uuid4())

    assert await fetch_value(run_slot.claimed.connection, "SELECT count(*) FROM organizations") == 0


@pytest.mark.parametrize("seats", [0, 6])
async def test_a_new_workspace_starts_with_1_to_5_seats(db: DatabaseAccess, seats: int) -> None:
    found = services(db, FixedSeats(paid=0))

    with pytest.raises(AppError, match="seats_invalid"):
        await found.lifecycle.create(TenancyScope(uuid.uuid4()), "Acme", seats)


async def test_a_taken_slug_gets_the_next_number(db: DatabaseAccess) -> None:
    found = services(db, FixedSeats(paid=0))

    first = await created(found, uuid.uuid4(), "Acme")
    second = await created(found, uuid.uuid4(), "ACME")

    assert (first.slug, second.slug) == ("acme", "acme-2")


async def test_a_suspended_workspace_closes_to_its_members_until_resumed(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    found, owner = services(db, FixedSeats(paid=0)), uuid.uuid4()
    workspace = await created(found, owner)
    platform = TenancyScope(org_id=workspace.org_id)
    as_owner = TenancyScope(owner, workspace.org_id)

    await found.lifecycle.suspend(platform, SuspensionSource.PLATFORM, "Unpaid invoice")
    with pytest.raises(AppError, match="workspace_not_active"):
        await found.lifecycle.suspend(platform, SuspensionSource.BILLING, "Again")
    with pytest.raises(AppError, match="workspace_suspended"):
        await found.members.leave(as_owner)
    await found.lifecycle.resume(platform)
    with pytest.raises(AppError, match="workspace_not_suspended"):
        await found.lifecycle.resume(platform)

    connection = run_slot.claimed.connection
    assert await fetch_value(connection, "SELECT state FROM organizations") == "active"
    assert await audit_actions(connection) == ["workspace_created", "suspended", "resumed"]


async def test_a_new_store_account_asks_mail_for_its_mailbox(db: DatabaseAccess) -> None:
    class Mailboxes(MailboxProvisioner):
        requests: ClassVar[list[MailboxRequest]] = []

        async def vet(self, local_part: str) -> str | None:
            del local_part
            return None

        async def provision(self, request: MailboxRequest) -> MailboxOutcome:
            self.requests.append(request)
            return MailboxOutcome(None, "ready", None)

    boxes = Mailboxes()
    ports = PortDirectory()
    ports.install([SEAT_ALLOWANCE.bind(FixedSeats(paid=0)), MAILBOX_PROVISIONER.bind(boxes)])
    lifecycle = Lifecycle(
        db.transactions,
        EventOutbox(EventTypes(list(WORKSPACES.events))),
        WorkspaceAuditLog(),
        ports,
    )
    owner = uuid.uuid4()

    workspace = await lifecycle.create(TenancyScope(owner), "Acme Store", 5, AccountKind.STORE)

    assert boxes.requests == [
        MailboxRequest(workspace.org_id, owner, "acme-store", "Acme Store", "store")
    ]
