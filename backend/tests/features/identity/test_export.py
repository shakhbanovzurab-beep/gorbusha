"""The export archive of everything Gorbusha keeps about a person (identity step 7b)."""

import io
import zipfile
from uuid import UUID

import httpx
from redis.asyncio import Redis

from gorbusha.composition.features import FEATURES, account_data_specs
from gorbusha.core.account_data.handlers import ACCOUNT_DATA_HANDLERS
from gorbusha.core.account_data.spec import Treatment
from gorbusha.core.email.account_data import CoreAccountData
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.agent.application.account_data import AgentAccountData
from gorbusha.features.billing.application.account_data import BillingAccountData
from gorbusha.features.calendar.application.account_data import CalendarAccountData
from gorbusha.features.capture.application.account_data import CaptureAccountData
from gorbusha.features.catalog.application.account_data import CatalogAccountData
from gorbusha.features.connectors.application.account_data import ConnectorsAccountData
from gorbusha.features.files.application.account_data import FilesAccountData
from gorbusha.features.identity.application.account_data import IdentityAccountData
from gorbusha.features.identity.application.export_runner import ExportRunner
from gorbusha.features.mail.application.account_data import MailAccountData
from gorbusha.features.meetings.application.account_data import MeetingsAccountData
from gorbusha.features.memory.application.account_data import MemoryAccountData
from gorbusha.features.messaging.application.account_data import MessagingAccountData
from gorbusha.features.notes.application.account_data import NotesAccountData
from gorbusha.features.notifications.application.account_data import (
    NotificationsAccountData,
)
from gorbusha.features.orders.application.account_data import OrdersAccountData
from gorbusha.features.studio.application.account_data import StudioAccountData
from gorbusha.features.tasks.application.account_data import TasksAccountData
from gorbusha.features.whiteboards.application.account_data import WhiteboardsAccountData
from gorbusha.features.workspaces.application.account_data import WorkspacesAccountData
from gorbusha.features.workspaces.infrastructure.audit_log import WorkspaceAuditLog
from tests.core.storage.adapters import slot_storage
from tests.features.identity.account_bench import (
    AccountBench,
    BenchOptions,
    account_bench,
)
from tests.features.identity.test_profile import bearer, png
from tests.features.identity.test_sign_in import EMAIL, account, login
from tests.features.messaging.bench import seal_with_test_key
from tests.harness.connections import fetch_rows
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot
from tests.harness.shared_services import SlotBucket

OTHER_EMAIL = "someone.else@example.com"


def runner_of(
    bench: AccountBench,
    db: DatabaseAccess,
    bucket: SlotBucket,
    valkey: Redis,
) -> ExportRunner:
    storages = slot_storage(bucket)
    objects = storages.objects
    uploads = storages.uploads
    identity = IdentityAccountData(db.transactions, bench.directory, (objects, uploads))
    ports = PortDirectory()
    ports.install(
        [
            ACCOUNT_DATA_HANDLERS.bind(CoreAccountData(db.transactions)),
            ACCOUNT_DATA_HANDLERS.bind(identity),
            ACCOUNT_DATA_HANDLERS.bind(
                WorkspacesAccountData(
                    db.transactions, EventOutbox(EventTypes([])), WorkspaceAuditLog()
                )
            ),
            ACCOUNT_DATA_HANDLERS.bind(BillingAccountData(db.transactions)),
            ACCOUNT_DATA_HANDLERS.bind(FilesAccountData(db.transactions, (objects, uploads))),
            ACCOUNT_DATA_HANDLERS.bind(NotesAccountData(db.transactions, (objects, uploads))),
            ACCOUNT_DATA_HANDLERS.bind(TasksAccountData(db.transactions, ports)),
            ACCOUNT_DATA_HANDLERS.bind(AgentAccountData(db.transactions, valkey)),
            ACCOUNT_DATA_HANDLERS.bind(CaptureAccountData(db.transactions)),
            ACCOUNT_DATA_HANDLERS.bind(MemoryAccountData(db.transactions, valkey)),
            ACCOUNT_DATA_HANDLERS.bind(MeetingsAccountData(db.transactions)),
            ACCOUNT_DATA_HANDLERS.bind(StudioAccountData(db.transactions)),
            ACCOUNT_DATA_HANDLERS.bind(ConnectorsAccountData(db.transactions)),
            ACCOUNT_DATA_HANDLERS.bind(CatalogAccountData(db.transactions, objects)),
            ACCOUNT_DATA_HANDLERS.bind(OrdersAccountData(db.transactions)),
            ACCOUNT_DATA_HANDLERS.bind(
                MessagingAccountData(db.transactions, ports, seal=seal_with_test_key())
            ),
            ACCOUNT_DATA_HANDLERS.bind(MailAccountData(db.transactions, objects)),
            ACCOUNT_DATA_HANDLERS.bind(CalendarAccountData(db.transactions)),
            ACCOUNT_DATA_HANDLERS.bind(WhiteboardsAccountData(db.transactions)),
            ACCOUNT_DATA_HANDLERS.bind(NotificationsAccountData(db.transactions)),
        ]
    )
    return ExportRunner(db.transactions, ports, (objects, uploads), bench.email)


async def run_due(runner: ExportRunner) -> list[UUID]:
    jobs = await runner.start_due()
    for job_id in jobs:
        await runner.make(job_id)
    return jobs


async def test_the_archive_has_every_covered_table_and_nothing_of_another_account(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis,
    bucket: SlotBucket,
) -> None:  # fmt: skip
    objects = slot_storage(bucket).objects
    options = BenchOptions(objects=objects)
    async with account_bench(db.transactions, valkey, redis_cache, options) as bench:
        other = await account(bench, run_slot, email=OTHER_EMAIL)
        await account(bench, run_slot)
        headers = bearer((await login(bench))["access_token"])
        await bench.http.put("/v1/me/avatar", content=png(), headers=headers)
        first = (await bench.http.post("/v1/me/exports", headers=headers)).json()
        again = (await bench.http.post("/v1/me/exports", headers=headers)).json()
        jobs = await run_due(runner_of(bench, db, bucket, valkey))
        latest = (await bench.http.get("/v1/me/exports/latest", headers=headers)).json()
    async with httpx.AsyncClient() as http:
        archive = zipfile.ZipFile(io.BytesIO((await http.get(latest["download_url"])).content))

    covered = {
        f"{spec.owner}/{coverage.table}.jsonl"
        for spec in account_data_specs(FEATURES)
        for coverage in spec.tables
        if coverage.treatment is not Treatment.EXPIRES
    }
    names = set(archive.namelist())
    everything = b"".join(archive.read(name) for name in names)
    mailed = await fetch_rows(
        run_slot.claimed.connection,
        "SELECT 1 FROM email_messages WHERE template = 'identity.export_ready'",
    )
    assert (first["state"], again["id"]) == ("queued", first["id"])
    assert jobs == [UUID(first["id"])]
    assert latest["state"] == "ready"
    assert covered | {"manifest.json"} <= names
    assert any(name.startswith("identity/avatars/") for name in names)
    assert EMAIL.encode() in archive.read("identity/users.jsonl")
    assert b"password_hash" not in everything
    assert str(other).encode() not in everything
    assert OTHER_EMAIL.encode() not in everything
    assert len(mailed) == 1


async def test_a_fourth_request_in_a_day_is_refused(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis
) -> None:
    async with account_bench(db.transactions, valkey, redis_cache) as bench:
        await account(bench, run_slot)
        headers = bearer((await login(bench))["access_token"])
        missing = await bench.http.get("/v1/me/exports/latest", headers=headers)
        answers = []
        for _ in range(4):
            answers.append(await bench.http.post("/v1/me/exports", headers=headers))
            await run_slot.claimed.connection.execute(
                "UPDATE data_export_jobs SET state = 'failed', error_code = 'export_failed' "
                "WHERE state = 'queued'"
            )

    assert (missing.status_code, missing.json()["error"]["code"]) == (404, "export_not_found")
    assert [answer.status_code for answer in answers] == [202, 202, 202, 429]
    assert answers[-1].json()["error"]["code"] == "export_limit"


async def test_a_kept_archive_goes_after_7_days_and_a_stuck_job_is_given_up(
    db: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis,
    bucket: SlotBucket,
) -> None:  # fmt: skip
    connection = run_slot.claimed.connection
    async with account_bench(db.transactions, valkey, redis_cache) as bench:
        await account(bench, run_slot)
        headers = bearer((await login(bench))["access_token"])
        runner = runner_of(bench, db, bucket, valkey)
        await bench.http.post("/v1/me/exports", headers=headers)
        await run_due(runner)
        await connection.execute(
            "UPDATE data_export_jobs SET expires_at = now() - interval '1 minute'"
        )
        expired = (await bench.http.get("/v1/me/exports/latest", headers=headers)).json()
        purged = await runner.purge()
        await bench.http.post("/v1/me/exports", headers=headers)
        await connection.execute("UPDATE data_export_jobs SET attempts = 3")
        given_up = await runner.start_due()

    archives = [item async for item in slot_storage(bucket).objects.list_objects("exports/")]
    [job] = await fetch_rows(connection, "SELECT state, error_code FROM data_export_jobs")
    assert expired["download_url"] is None
    assert purged == 1
    assert archives == []
    assert given_up == []
    assert job == {"state": "failed", "error_code": "export_failed"}
