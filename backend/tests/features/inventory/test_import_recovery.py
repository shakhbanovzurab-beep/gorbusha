"""A store's price list whose import task is lost is finished or closed, never left waiting."""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

from gorbusha.core.config.roles import ProcessRole
from gorbusha.features.inventory.application.import_recovery import ImportRecovery
from tests.features.inventory.products_world import PriceLog
from tests.features.inventory.test_imports import Tasks
from tests.features.inventory.test_price_lists import Uploads, service
from tests.features.inventory.test_products import seed
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_url,
)
from tests.harness.run_slot import RunSlot

HEADER = "Наименование,Артикул,Закупка,Цена продажи,Остаток,Категория\n"
PHONE = "Phone,B-2,1000,1500,5,Смартфоны\n"
CASE = "Case,C-3,100,200,3,Аксессуары\n"


@asynccontextmanager
async def recovery(run_slot: RunSlot, tasks: Tasks, minutes: int) -> AsyncIterator[ImportRecovery]:
    """The sweep as the workers run it, some minutes after the uploads."""
    shape = ProcessShape(role=ProcessRole.WORKERS)
    async with open_database_access(slot_url(run_slot), shape) as workers:
        yield ImportRecovery(
            workers.transactions,
            tasks,
            clock=lambda: datetime.now(UTC) + timedelta(minutes=minutes),
        )


async def test_a_lost_import_is_sent_again_and_replaces_as_the_first_would(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    store, _, _ = await seed(db)
    uploads = Uploads()
    imports, _, _, tasks = service(db, uploads, PriceLog())
    created = await imports.create_price_list(
        store, uuid.uuid4(), uploads.add("1.csv", HEADER + PHONE + CASE)
    )
    lost = Tasks()

    async with recovery(run_slot, lost, 5) as early:
        await early.run()
    assert lost.sent == []
    async with recovery(run_slot, lost, 11) as late:
        await late.run()
    [first] = lost.sent
    assert (first.price_list_id, first.object_key, first.replace) == (
        created.id,
        tasks.sent[-1].object_key,
        False,
    )
    await imports.run(first)

    await imports.replace_price_list_file(
        store, uuid.uuid4(), created.id, uploads.add("2.csv", HEADER + PHONE)
    )
    async with recovery(run_slot, lost, 11) as late:
        await late.run()
    assert lost.sent[-1].replace is True
    await imports.run(lost.sent[-1])

    detail = await imports.read_price_list(store, created.id)
    assert (detail.price_list.status, [item.sku for item in detail.products]) == ("ready", ["B-2"])


async def test_a_list_nobody_finishes_is_marked_failed(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    store, _, _ = await seed(db)
    uploads, lost = Uploads(), Tasks()
    imports, _, _, _ = service(db, uploads, PriceLog())
    await imports.create_price_list(store, uuid.uuid4(), uploads.add("1.csv", HEADER + PHONE))

    async with recovery(run_slot, lost, 46) as last:
        await last.run()

    [listed] = await imports.list_price_lists(store)
    assert lost.sent == []
    assert (listed.status, listed.error_code) == ("failed", "import_failed")


async def test_a_repeated_delivery_of_a_finished_import_changes_nothing(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    store, _, _ = await seed(db)
    uploads = Uploads()
    imports, _, _, tasks = service(db, uploads, PriceLog())
    upload = uploads.add("1.csv", HEADER + PHONE)
    await imports.create_price_list(store, uuid.uuid4(), upload)
    await imports.run(tasks.sent[-1])
    uploads.files[upload] = ("1.csv", b"broken")

    await imports.run(tasks.sent[-1])

    [listed] = await imports.list_price_lists(store)
    assert (listed.status, listed.items_count) == ("ready", 1)
