"""Handing a shared file over to a workspace: workspaces' `KnowledgeTransfer` port (step 9a)."""

import asyncio
import uuid
from dataclasses import dataclass
from http import HTTPStatus

import pytest

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.workspaces.application.account_policy import AccountAccessPolicy
from gorbusha.features.workspaces.application.knowledge_transfer import (
    TransferScopeMismatchError,
    WorkspaceKnowledgeTransfer,
)
from gorbusha.features.workspaces.contracts import AccessLevel, TransferredFile, Viewer
from gorbusha.features.workspaces.infrastructure.audit_log import WorkspaceAuditLog
from gorbusha.features.workspaces.module import WORKSPACES
from tests.features.workspaces.probe_resources import FILES
from tests.features.workspaces.services import (
    FixedSeats,
    audit_actions,
    created,
    event_types,
    grant,
    join,
    services,
    share,
)
from tests.harness.connections import fetch_rows, fetch_value
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


@dataclass(frozen=True, slots=True)
class Shared:
    """Carol's file shared into A for a team and into B for everyone; Bob is in the team."""

    org_a: uuid.UUID
    org_b: uuid.UUID
    alice: uuid.UUID
    bob: uuid.UUID
    carol: uuid.UUID
    frank: uuid.UUID
    team: uuid.UUID
    carol_in_a: uuid.UUID
    file_id: uuid.UUID
    item_a: uuid.UUID
    item_b: uuid.UUID


def transfer_port() -> WorkspaceKnowledgeTransfer:
    return WorkspaceKnowledgeTransfer(
        EventOutbox(EventTypes(list(WORKSPACES.events))), WorkspaceAuditLog()
    )


async def shared_file(db: DatabaseAccess, run_slot: RunSlot) -> Shared:
    found = services(db, FixedSeats(paid=10))
    alice, bob, carol, frank = (uuid.uuid4() for _ in range(4))
    a = (await created(found, alice)).org_id
    b = (await created(found, frank)).org_id
    carol_in_a, bob_in_a, carol_in_b = (
        await join(db, a, carol),
        await join(db, a, bob),
        await join(db, b, carol),
    )
    connection = run_slot.claimed.connection
    team = uuid.uuid4()
    await connection.execute(
        "INSERT INTO teams (id, org_id, name, color, private)"
        " VALUES (%s, %s, 'Core', 'violet', true)",
        (team, a),
    )
    await connection.execute(
        "INSERT INTO team_members (team_id, membership_id, org_id) VALUES (%s, %s, %s)",
        (team, bob_in_a, a),
    )
    file_id = uuid.uuid4()
    await connection.execute(
        "INSERT INTO probe_files (id, user_id) VALUES (%s, %s)", (file_id, carol)
    )
    item_a = await share(connection, a, file_id, carol_in_a, "selected")
    await grant(connection, a, item_a, "team", team)
    item_b = await share(connection, b, file_id, carol_in_b, "organization")
    await connection.execute("DELETE FROM outbox_messages")
    await connection.execute("DELETE FROM org_audit_events")
    return Shared(a, b, alice, bob, carol, frank, team, carol_in_a, file_id, item_a, item_b)


async def readers(db: DatabaseAccess, shared: Shared) -> set[uuid.UUID]:
    """Who of the four may read the file now, through the policy and row-level security."""
    found = set()
    for person in (shared.alice, shared.bob, shared.carol, shared.frank):
        async with db.transactions.begin(TenancyScope(person), read_only=True) as session:
            ids = await AccountAccessPolicy().filter_readable(
                session, FILES, [shared.file_id], Viewer(person)
            )
        if ids:
            found.add(person)
    return found


async def transfer(
    db: DatabaseAccess, shared: Shared, org_id: uuid.UUID, *, adopt: bool = True
) -> TransferredFile:
    """The transfer as files' route will run it: the port, then the file joins the workspace."""
    scope = TenancyScope(shared.carol, org_id)
    async with db.transactions.begin(scope) as session:
        result = await transfer_port().transfer(session, org_id, shared.file_id, shared.carol)
        if adopt:
            await session.execute(
                FILES.table.update()
                .where(FILES.table.c.id == shared.file_id)
                .values(org_id=org_id, access=result.level)
            )
    return result


async def test_the_file_becomes_the_workspace_upload_and_opens_to_its_members(
    db: DatabaseAccess, probe_resources: None, run_slot: RunSlot
) -> None:
    shared = await shared_file(db, run_slot)
    connection = run_slot.claimed.connection
    # Личный файл читает только владелец: записи о шаринге ничего не открывают.
    assert await readers(db, shared) == {shared.carol}

    result = await transfer(db, shared, shared.org_a)

    assert result == TransferredFile(shared.item_a, AccessLevel.SELECTED)
    items = await fetch_rows(
        connection, "SELECT id, source_kind FROM workspace_knowledge_items ORDER BY id"
    )
    assert [(row["id"], row["source_kind"]) for row in items] == [(shared.item_a, "upload")]
    grants = await fetch_rows(
        connection, "SELECT resource_kind, resource_id, grantee_kind FROM resource_grants"
    )
    assert sorted((g["resource_kind"], g["resource_id"], g["grantee_kind"]) for g in grants) == [
        ("file", shared.file_id, "member"),
        ("file", shared.file_id, "team"),
    ]
    # Файл аккаунта читают все его люди, Фрэнк из B — нет.
    assert await readers(db, shared) == {shared.alice, shared.bob, shared.carol}
    assert await audit_actions(connection) == ["file_transferred"]
    audit = await fetch_rows(
        connection,
        "SELECT org_id, actor_membership_id, target_kind, target_id FROM org_audit_events",
    )
    assert [tuple(row.values()) for row in audit] == [
        (shared.org_a, shared.carol_in_a, "file", shared.file_id)
    ]
    assert await event_types(connection) == ["workspaces.knowledge_item.removed"]
    payload = await fetch_value(connection, "SELECT payload FROM outbox_messages")
    assert payload == {"org_id": str(shared.org_b), "item_id": str(shared.item_b)}


async def test_a_file_not_shared_there_by_its_owner_is_refused_and_nothing_changes(
    db: DatabaseAccess, probe_resources: None, run_slot: RunSlot
) -> None:
    shared = await shared_file(db, run_slot)
    connection = run_slot.claimed.connection
    await connection.execute(
        "DELETE FROM workspace_knowledge_items WHERE id = %s", (shared.item_a,)
    )
    before = await fetch_rows(connection, "SELECT * FROM workspace_knowledge_items ORDER BY id")

    with pytest.raises(AppError, match="share_first") as refused:
        await transfer(db, shared, shared.org_a, adopt=False)
    stranger = TenancyScope(shared.alice, shared.org_b)
    with pytest.raises(AppError, match="workspace_not_found"):
        async with db.transactions.begin(stranger) as session:
            await transfer_port().transfer(session, shared.org_b, shared.file_id, shared.alice)
    with pytest.raises(TransferScopeMismatchError):
        async with db.transactions.begin(TenancyScope(shared.carol)) as session:
            await transfer_port().transfer(session, shared.org_b, shared.file_id, shared.carol)

    assert refused.value.status == HTTPStatus.CONFLICT
    assert await fetch_rows(connection, "SELECT * FROM workspace_knowledge_items ORDER BY id") == (
        before
    )
    assert await audit_actions(connection) == []
    assert await event_types(connection) == []


async def test_a_repeat_answers_the_same_item_and_writes_nothing_more(
    db: DatabaseAccess, probe_resources: None, run_slot: RunSlot
) -> None:
    shared = await shared_file(db, run_slot)
    connection = run_slot.claimed.connection

    first = await transfer(db, shared, shared.org_a)
    again = await transfer(db, shared, shared.org_a, adopt=False)

    assert again == first
    assert await audit_actions(connection) == ["file_transferred"]
    assert await event_types(connection) == ["workspaces.knowledge_item.removed"]


async def test_two_transfers_of_one_file_hand_it_to_one_workspace_without_a_deadlock(
    db: DatabaseAccess, probe_resources: None, run_slot: RunSlot
) -> None:
    shared = await shared_file(db, run_slot)
    connection = run_slot.claimed.connection

    outcomes = await asyncio.gather(
        transfer(db, shared, shared.org_a),
        transfer(db, shared, shared.org_b),
        return_exceptions=True,
    )

    won = [o for o in outcomes if isinstance(o, TransferredFile)]
    refused = [o for o in outcomes if isinstance(o, AppError)]
    assert len(won) == 1
    assert [error.code for error in refused] == ["share_first"]
    kept = await fetch_rows(connection, "SELECT id, source_kind FROM workspace_knowledge_items")
    assert [(row["id"], row["source_kind"]) for row in kept] == [(won[0].item_id, "upload")]
    assert await audit_actions(connection) == ["file_transferred"]
