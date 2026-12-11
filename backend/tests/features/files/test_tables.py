"""Files' tables: the shareable `file` resource obeys the access rules; usage is never negative."""

import uuid

import psycopg
import pytest
import sqlalchemy as sa

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.files.application.visibility import visible_files
from gorbusha.features.files.infrastructure.file_records import FILE_RESOURCE, StorageFileRecord
from gorbusha.features.workspaces.application.access_policy import WorkspaceAccessPolicy
from gorbusha.features.workspaces.contracts import Viewer
from gorbusha.features.workspaces.infrastructure.audit_log import WorkspaceAuditLog
from gorbusha.features.workspaces.module import WORKSPACES
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot
from tests.support.isolation import assert_isolated

# Обязательные колонки строки файла, общие для всего мира проверки.
FILE_COLUMNS = {
    "name": "Report.pdf",
    "content_type": "application/pdf",
    "size_bytes": 1024,
    "object_key": "u/probe/f/probe",
}


def policy() -> WorkspaceAccessPolicy:
    return WorkspaceAccessPolicy(
        EventOutbox(EventTypes(list(WORKSPACES.events))), WorkspaceAuditLog()
    )


@pytest.mark.isolation(resource="file")
async def test_the_files_a_person_sees_obey_the_access_rules(
    db: DatabaseAccess,
    run_slot: RunSlot,
) -> None:
    async def path(viewer: Viewer) -> set[uuid.UUID]:
        async with db.transactions.begin(TenancyScope(viewer.user_id), read_only=True) as session:
            return {
                row.id for row in (await session.scalars(visible_files(policy(), viewer))).all()
            }

    await assert_isolated(run_slot.claimed.connection, FILE_RESOURCE, path, FILE_COLUMNS)


async def test_a_hidden_file_is_seen_by_nobody_not_even_its_owner(db: DatabaseAccess) -> None:
    owner = uuid.uuid4()
    shown, hidden = uuid.uuid4(), uuid.uuid4()
    scope = TenancyScope(owner)
    async with db.transactions.begin(scope) as session:
        session.add_all(
            [
                StorageFileRecord(id=shown, user_id=owner, **FILE_COLUMNS),
                StorageFileRecord(
                    id=hidden, user_id=owner, deleted_at=sa.func.now(), **FILE_COLUMNS
                ),
            ]
        )
    async with db.transactions.begin(scope, read_only=True) as session:
        seen = {
            row.id for row in (await session.scalars(visible_files(policy(), Viewer(owner)))).all()
        }

    assert seen == {shown}


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO storage_usage (user_id, used_bytes) VALUES (%s, -1)",
        "INSERT INTO storage_usage (user_id, reserved_bytes) VALUES (%s, -1)",
        "INSERT INTO storage_usage (user_id, reminders_sent) VALUES (%s, 1)",
        "INSERT INTO storage_files"
        " (id, user_id, org_id, name, content_type, size_bytes, object_key)"
        " VALUES (%s, gen_random_uuid(), gen_random_uuid(), 'a', 'b', 1, 'k')",
    ],
)
async def test_the_database_refuses_negative_usage_and_broken_rows(
    db: DatabaseAccess, run_slot: RunSlot, statement: str
) -> None:
    connection = run_slot.claimed.connection

    with pytest.raises(psycopg.errors.CheckViolation):
        await connection.execute(statement, (uuid.uuid4(),))
