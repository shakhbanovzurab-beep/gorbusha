"""Workspaces' services over the run's slot, and the rows other tests build on."""

import uuid
from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.workspaces.application.lifecycle import CreatedWorkspace, Lifecycle
from gorbusha.features.workspaces.application.members import Members
from gorbusha.features.workspaces.contracts import SEAT_ALLOWANCE, PaidSeats
from gorbusha.features.workspaces.domain.accounts import job_title_of
from gorbusha.features.workspaces.domain.roles import WorkspaceRole
from gorbusha.features.workspaces.infrastructure.audit_log import WorkspaceAuditLog
from gorbusha.features.workspaces.infrastructure.organization_records import Membership
from gorbusha.features.workspaces.module import WORKSPACES
from tests.harness.connections import Connection, fetch_rows
from tests.harness.database_access import DatabaseAccess


@dataclass(slots=True)
class FixedSeats:
    """Billing's seats as a test sets them: the same number for every workspace."""

    paid: int
    trials: list[tuple[uuid.UUID, int]] = field(default_factory=list)

    async def seats(self, _session: AsyncSession, _org_id: uuid.UUID) -> PaidSeats:
        return PaidSeats(self.paid, None)

    async def start_trial(self, _session: AsyncSession, org_id: uuid.UUID, seats: int) -> PaidSeats:
        self.trials.append((org_id, seats))
        self.paid = seats
        return PaidSeats(seats, None)


@dataclass(frozen=True, slots=True)
class Services:
    lifecycle: Lifecycle
    members: Members


def ports_with(seats: FixedSeats | None) -> PortDirectory:
    """Ports with billing's seats bound, or with nothing bound."""
    ports = PortDirectory()
    ports.install([SEAT_ALLOWANCE.bind(seats)] if seats is not None else [])
    return ports


def services(db: DatabaseAccess, seats: FixedSeats | None) -> Services:
    outbox, audit, ports = (
        EventOutbox(EventTypes(list(WORKSPACES.events))),
        WorkspaceAuditLog(),
        ports_with(seats),
    )
    return Services(
        Lifecycle(db.transactions, outbox, audit, ports),
        Members(db.transactions, outbox, audit),
    )


async def created(found: Services, owner: uuid.UUID, name: str = "Acme") -> CreatedWorkspace:
    """A workspace the owner created in."""
    return await found.lifecycle.create(TenancyScope(owner), name, seats=5)


async def join(
    db: DatabaseAccess,
    org_id: uuid.UUID,
    person: uuid.UUID,
    role: WorkspaceRole = WorkspaceRole.MEMBER,
) -> uuid.UUID:
    """An active membership of the workspace, written as the database keeps it."""
    membership_id = uuid.uuid4()
    async with db.transactions.begin(TenancyScope(person, org_id)) as session:
        session.add(
            Membership(
                id=membership_id,
                org_id=org_id,
                user_id=person,
                role=role.value,
                job_title=job_title_of(role).value,
            )
        )
    return membership_id


async def share(
    connection: Connection, org_id: uuid.UUID, file_id: uuid.UUID, sharer: uuid.UUID, access: str
) -> uuid.UUID:
    """A personal item of the file in the workspace, with the grant of whoever added it."""
    item = uuid.uuid4()
    await connection.execute(
        "INSERT INTO workspace_knowledge_items"
        " (id, org_id, source_kind, file_id, access, added_by_membership_id)"
        " VALUES (%s, %s, 'personal', %s, %s, %s)",
        (item, org_id, file_id, access, sharer),
    )
    await grant(connection, org_id, item, "member", sharer)
    return item


async def grant(
    connection: Connection, org_id: uuid.UUID, item: uuid.UUID, kind: str, grantee: uuid.UUID
) -> None:
    """Grant a knowledge item to a member or a team."""
    await connection.execute(
        "INSERT INTO resource_grants (org_id, resource_kind, resource_id, grantee_kind, grantee_id)"
        " VALUES (%s, 'knowledge_item', %s, %s, %s)",
        (org_id, item, kind, grantee),
    )


async def audit_actions(connection: Connection) -> list[str]:
    rows = await fetch_rows(
        connection, "SELECT action FROM org_audit_events ORDER BY created_at, action"
    )
    return [row["action"] for row in rows]


async def event_types(connection: Connection) -> list[str]:
    rows = await fetch_rows(
        connection, "SELECT event_type FROM outbox_messages ORDER BY occurred_at, id"
    )
    return [row["event_type"] for row in rows]
