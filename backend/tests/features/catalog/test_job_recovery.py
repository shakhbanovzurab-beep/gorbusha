"""Price lists and exports whose task is lost are finished or closed, never left waiting."""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import cast

import pytest
import sqlalchemy as sa

from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.core.tasks.declaration import TaskDeclaration
from gorbusha.core.tasks.errors import TaskQueueUnavailableError
from gorbusha.core.tasks.payloads import TaskPayload
from gorbusha.features.catalog.application.exports import CatalogExports, ExportDraft
from gorbusha.features.catalog.application.importer import PriceListImporter
from gorbusha.features.catalog.application.job_recovery import CatalogJobRecovery
from gorbusha.features.catalog.application.tasks import ParsePriceListPayload
from gorbusha.features.catalog.domain.imports import ParseResult
from gorbusha.features.catalog.infrastructure.records import (
    CatalogProduct,
    PriceList,
    PriceListImport,
)
from gorbusha.features.catalog.infrastructure.work_records import CatalogExport
from tests.features.catalog.catalog_seats import QueuedTasks
from tests.features.catalog.export_bench import Storage as ExportStorage
from tests.features.catalog.export_bench import row
from tests.features.catalog.export_bench import seed as seed_exports
from tests.features.catalog.test_import_run import importer, seed
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_url,
)
from tests.harness.run_slot import RunSlot

DATA = "Наименование;Цена;Остаток\niPhone 15;1000;4\n".encode()
FILE_KEY = "k"


class ClosedQueue:
    """A queue that accepts nothing."""

    async def send[P: TaskPayload](self, task: TaskDeclaration[P], payload: P) -> str:
        del payload
        raise TaskQueueUnavailableError(task.queue)


@asynccontextmanager
async def recovery(
    run_slot: RunSlot,
    jobs: tuple[PriceListImporter, CatalogExports],
    tasks: QueuedTasks | ClosedQueue,
    later: timedelta,
) -> AsyncIterator[CatalogJobRecovery]:
    """The sweep as the workers run it, some time after the jobs were started."""
    shape = ProcessShape(role=ProcessRole.WORKERS)
    async with open_database_access(slot_url(run_slot), shape) as workers:
        yield CatalogJobRecovery(
            workers.transactions, jobs, tasks, clock=lambda: datetime.now(UTC) + later
        )


def exports_of(db: DatabaseAccess) -> CatalogExports:
    return CatalogExports(db.transactions, cast("ObjectStorage", ExportStorage()), QueuedTasks())


async def start_run(db: DatabaseAccess, org: uuid.UUID, price_id: uuid.UUID) -> None:
    async with db.transactions.begin(TenancyScope(org_id=org)) as session:
        session.add(
            PriceListImport(
                id=uuid.uuid4(), org_id=org, price_list_id=price_id, status="processing"
            )
        )


async def state(db: DatabaseAccess, org: uuid.UUID) -> tuple[str, str | None, str]:
    """The list's status and code, and the status of its run."""
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        found = (
            await session.execute(
                sa.select(PriceList.status, PriceList.error_code, PriceListImport.status).join(
                    PriceListImport, PriceListImport.price_list_id == PriceList.id
                )
            )
        ).one()
    return found[0], found[1], found[2]


async def test_a_lost_parse_is_sent_again_and_finishes_the_list(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    org, price_id = await seed(db)
    await start_run(db, org, price_id)
    service, tasks = importer(db, DATA), QueuedTasks()

    async with recovery(run_slot, (service, exports_of(db)), tasks, timedelta(0)) as fresh:
        await fresh.run()
    assert tasks.sent == []
    async with recovery(run_slot, (service, exports_of(db)), tasks, timedelta(minutes=11)) as late:
        await late.run()

    [(name, payload)] = tasks.sent
    assert name == "catalog.parse_price_list"
    assert isinstance(payload, ParsePriceListPayload)
    assert (payload.org_id, payload.price_list_id, payload.file_key) == (org, price_id, FILE_KEY)
    await service.run(org, price_id, payload.file_key)
    assert await state(db, org) == ("ready", None, "ready")


async def test_a_list_nobody_finishes_fails_and_may_be_refreshed(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    org, price_id = await seed(db)
    await start_run(db, org, price_id)
    tasks = QueuedTasks()
    jobs = (importer(db, DATA), exports_of(db))

    async with recovery(run_slot, jobs, ClosedQueue(), timedelta(minutes=11)) as refused:
        await refused.run()
    assert await state(db, org) == ("processing", None, "processing")
    async with recovery(run_slot, jobs, tasks, timedelta(minutes=46)) as last:
        await last.run()

    assert tasks.sent == []
    assert await state(db, org) == ("failed", "import_failed", "failed")


async def test_a_repeated_delivery_of_a_finished_run_parses_nothing(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    org, price_id = await seed(db)
    await start_run(db, org, price_id)
    await importer(db, DATA).run(org, price_id, FILE_KEY)

    await importer(db, b"%broken").run(org, price_id, FILE_KEY)
    await importer(db, DATA).abandon(org, price_id, FILE_KEY)

    assert await state(db, org) == ("ready", None, "ready")


async def test_a_slow_run_of_a_replaced_file_writes_nothing(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    """The file was replaced while the old one was being read: the new file is the truth."""
    del run_slot
    org, price_id = await seed(db)
    await start_run(db, org, price_id)
    service = importer(db, DATA)
    old = ParseResult((row("Old phone", "Acme", "1", "OLD", 1),), ())

    await service._write(org, price_id, old, "replaced")
    await service._fail(org, price_id, "import_failed", "replaced")

    assert await state(db, org) == ("processing", None, "processing")
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        products = await session.scalar(sa.select(sa.func.count()).select_from(CatalogProduct))
    assert products == 0


@pytest.mark.parametrize("left", ["queued", "running"])
async def test_an_export_its_worker_left_is_built_by_the_next_delivery(
    db: DatabaseAccess, run_slot: RunSlot, left: str
) -> None:
    del run_slot
    user, org = await seed_exports(db)
    exports = exports_of(db)
    created = await exports.create(org, user, ExportDraft("all", "csv", ("name",)))
    await exports._set_state(org, created.id, left)

    await exports.run(org, user, created.id)

    assert (await exports.status(org, user, created.id)).state == "ready"


async def test_a_stale_export_is_closed_and_a_ready_one_is_not(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    user, org = await seed_exports(db)
    exports = exports_of(db)
    ready = await exports.create(org, user, ExportDraft("all", "csv", ("name",)))
    await exports.run(org, user, ready.id)
    stale = await exports.create(org, user, ExportDraft("all", "csv", ("name",)))

    jobs = (importer(db, DATA), exports)
    async with recovery(run_slot, jobs, QueuedTasks(), timedelta(minutes=36)) as sweep:
        await sweep.run()

    async with db.transactions.begin(TenancyScope(user, org), read_only=True) as session:
        found = await session.execute(sa.select(CatalogExport.id, CatalogExport.state))
        states = {item.id: item.state for item in found}
    assert states == {ready.id: "ready", stale.id: "failed"}
