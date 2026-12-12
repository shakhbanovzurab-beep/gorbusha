"""Bulk import of a store price list into its assortment (2026-12-08)."""

import uuid
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import UTC, datetime
from decimal import Decimal
from typing import cast

from redis.asyncio import Redis

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.ports.keys import PortBinding
from gorbusha.core.storage.port import ObjectInfo, ObjectStorage, ObjectStream
from gorbusha.core.tasks.declaration import TaskDeclaration
from gorbusha.core.tasks.payloads import TaskPayload
from gorbusha.features.catalog.contracts.price_lists import PRICE_LIST_READER
from gorbusha.features.files.contracts import UPLOADS, ClaimedObject, UploadPurpose
from gorbusha.features.inventory.application.assortment import AssortmentFilters
from gorbusha.features.inventory.application.imports import StoreProductImports
from gorbusha.features.inventory.application.products import StoreProducts
from gorbusha.features.inventory.application.tasks import ImportPriceListPayload
from gorbusha.features.inventory.infrastructure.import_jobs import ImportJobs
from gorbusha.features.orders.contracts.inventory import STORE_PURCHASES
from gorbusha.features.orders.infrastructure.inventory_reader import STORE_PURCHASES_READER
from gorbusha.features.sales.contracts.inventory import STORE_SALES
from gorbusha.features.sales.infrastructure.inventory_reader import STORE_SALES_READER
from tests.features.catalog.intake_bench import code_reader
from tests.features.inventory.test_products import seed
from tests.harness.database_access import DatabaseAccess
from tests.support.unused_objects import UNUSED_OBJECTS


class Jobs:
    """Valkey's job keys as a dictionary."""

    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    async def set(self, key: str, value: str, ex: int) -> None:
        del ex
        self.values[key] = value

    async def get(self, key: str) -> str | None:
        return self.values.get(key)


class Tasks:
    """The bulk queue: remembers what was sent."""

    def __init__(self) -> None:
        self.sent: list[ImportPriceListPayload] = []

    async def send[P: TaskPayload](self, task: TaskDeclaration[P], payload: P) -> str:
        del task
        assert isinstance(payload, ImportPriceListPayload)
        self.sent.append(payload)
        return "task"


def directory_of(*extra: PortBinding[object]) -> PortDirectory:
    directory = PortDirectory()
    directory.install(
        [
            STORE_PURCHASES.bind(STORE_PURCHASES_READER),
            STORE_SALES.bind(STORE_SALES_READER),
            PRICE_LIST_READER.bind(code_reader()),
            *extra,
        ]
    )
    return directory


def services(db: DatabaseAccess) -> tuple[StoreProductImports, StoreProducts]:
    directory = directory_of()
    imports = StoreProductImports(
        db.transactions,
        directory,
        (UNUSED_OBJECTS, ImportJobs(cast("Redis", Jobs()))),
        Tasks(),
    )
    return imports, StoreProducts(db.transactions, directory)


async def test_an_import_creates_updates_and_skips_bought_and_duplicate_rows(
    db: DatabaseAccess,
) -> None:
    store, _, _ = await seed(db)
    imports, products = services(db)
    first = await imports.import_bytes(
        store,
        "price.csv",
        _csv(
            (
                "Наименование,Артикул,Закупка,Цена продажи,Остаток,Поставщик,Категория",
                "Phone,A-1,2000,3000,5,ООО Поставщик,Смартфоны",
                "Case,B-2,100,200,3,ООО Поставщик,Аксессуары",
                "Cable,C-3,50,90,4,ООО Поставщик,Аксессуары",
                "Case again,B-2,100,200,3,ООО Поставщик,Аксессуары",
            )
        ),
    )

    assert (first.created, first.updated, first.skipped) == (2, 0, 2)
    assert {item.code for item in first.problems} == {"sku_is_bought", "duplicate_sku"}
    page = await products.list(store, AssortmentFilters())
    case = next(item for item in page.items if item.sku == "B-2")
    assert (case.name, case.stock, case.purchase_price, case.retail_price) == (
        "Case",
        3,
        Decimal("100.00"),
        Decimal("200.00"),
    )

    second = await imports.import_bytes(
        store,
        "price.csv",
        _csv(
            (
                "Наименование,Артикул,Закупка,Цена продажи",
                "Case updated,B-2,120,,7",
                "Cable,C-3,55,95,",
            )
        ),
    )
    page = await products.list(store, AssortmentFilters())
    updated = next(item for item in page.items if item.sku == "B-2")
    preserved = next(item for item in page.items if item.sku == "C-3")

    assert (second.created, second.updated, second.skipped) == (0, 2, 0)
    assert (updated.name, updated.purchase_price, updated.retail_price, updated.stock) == (
        "Case updated",
        Decimal("120.00"),
        Decimal("200.00"),
        3,
    )
    assert (preserved.purchase_price, preserved.retail_price, preserved.stock) == (
        Decimal("55.00"),
        Decimal("95.00"),
        4,
    )


class Uploads:
    """A ready price-list upload; every claim answers the same object."""

    def __init__(self, upload_id: uuid.UUID, size: int = 1024) -> None:
        self.upload_id = upload_id
        self.size = size

    async def claim(
        self, session: object, upload_id: uuid.UUID, purpose: UploadPurpose
    ) -> ClaimedObject:
        del session
        assert upload_id == self.upload_id
        assert purpose is UploadPurpose.PRICE_LIST
        return ClaimedObject(
            upload_id=upload_id,
            object_key=f"transient/{upload_id}.csv",
            size_bytes=self.size,
            content_type="text/csv",
            filename="price.csv",
        )


class Stream:
    """The stored bytes served in one chunk."""

    def __init__(self, data: bytes) -> None:
        self.data = data

    @property
    def info(self) -> ObjectInfo:
        return ObjectInfo("price.csv", len(self.data), "etag", datetime.now(UTC), "text/csv")

    async def chunks(self, size: int) -> AsyncIterator[bytes]:
        del size
        yield self.data


class Objects:
    """The bucket holding the uploaded bytes."""

    def __init__(self, data: bytes) -> None:
        self.data = data

    def open(self, key: str) -> AbstractAsyncContextManager[ObjectStream]:
        del key

        @asynccontextmanager
        async def streamed() -> AsyncIterator[ObjectStream]:
            yield Stream(self.data)

        return streamed()


async def test_an_upload_is_claimed_queued_and_read_in_the_background(db: DatabaseAccess) -> None:
    store, _, _ = await seed(db)
    upload = uuid.uuid4()
    directory = directory_of(cast("PortBinding[object]", UPLOADS.bind(Uploads(upload))))
    data = _csv(("Наименование,Артикул,Цена,Остаток", "Imported,B-2,100,4"))
    tasks = Tasks()
    imports = StoreProductImports(
        db.transactions,
        directory,
        (cast("ObjectStorage", Objects(data)), ImportJobs(cast("Redis", Jobs()))),
        tasks,
    )

    started = await imports.start(store, uuid.uuid4(), upload)
    assert started.status == "processing"
    await imports.run(tasks.sent[0])
    done = await imports.job(store, started.id)

    assert (done.status, done.created, done.updated, done.skipped) == ("done", 1, 0, 0)


async def test_an_unreadable_upload_ends_the_job_with_its_reason(db: DatabaseAccess) -> None:
    store, _, _ = await seed(db)
    upload = uuid.uuid4()
    directory = directory_of(cast("PortBinding[object]", UPLOADS.bind(Uploads(upload))))
    tasks = Tasks()
    imports = StoreProductImports(
        db.transactions,
        directory,
        (
            cast("ObjectStorage", Objects(b"\x89PNG\r\n\x1a\n0000")),
            ImportJobs(cast("Redis", Jobs())),
        ),
        tasks,
    )

    started = await imports.start(store, uuid.uuid4(), upload)
    await imports.run(tasks.sent[0])
    failed = await imports.job(store, started.id)

    assert (failed.status, failed.error) == ("failed", "store_import_image_file")


async def test_a_generated_sku_updates_a_manual_product_by_name(db: DatabaseAccess) -> None:
    store, _, _ = await seed(db)
    imports, products = services(db)
    await imports.import_bytes(
        store,
        "price.csv",
        _csv(("Наименование,Артикул,Цена", "Case,B-2,100")),
    )

    summary = await imports.import_bytes(
        store,
        "price.csv",
        _csv(("Наименование,Цена", "Case,300")),
    )
    page = await products.list(store, AssortmentFilters())
    cases = [item for item in page.items if item.name == "Case"]

    assert (summary.created, summary.updated) == (0, 1)
    assert len(cases) == 1
    assert (cases[0].sku, cases[0].purchase_price) == ("B-2", Decimal("300.00"))


async def test_an_import_keeps_memory_colour_and_country(db: DatabaseAccess) -> None:
    store, _, _ = await seed(db)
    imports, products = services(db)
    await imports.import_bytes(
        store,
        "price.csv",
        _csv(
            (
                "Наименование,Артикул,Закупка,Память,Цвет,Страна,Категория",
                "QA Phone,QA-1,1000,256 ГБ,Синий,Китай,QA",
            )
        ),
    )
    page = await products.list(store, AssortmentFilters())

    found = next(item for item in page.items if item.sku == "QA-1")
    assert (found.memory, found.color, found.country) == ("256 ГБ", "Синий", "Китай")


async def test_an_unrelated_store_sees_no_imported_rows(db: DatabaseAccess) -> None:
    store, _, _ = await seed(db)
    imports, products = services(db)
    await imports.import_bytes(
        store,
        "price.csv",
        _csv(("Наименование,Артикул,Цена", "Phone,B-2,100")),
    )

    other = await products.list(uuid.uuid4(), AssortmentFilters())
    assert all(item.sku != "B-2" for item in other.items)


def _csv(lines: tuple[str, ...]) -> bytes:
    return ("\n".join(lines) + "\n").encode()
