"""The store's stored price lists: upload, replace, open and delete (2026-12-21)."""

import uuid
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import UTC, datetime
from decimal import Decimal
from typing import cast

import pytest
from redis.asyncio import Redis

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.ports.keys import PortBinding
from gorbusha.core.storage.port import ObjectInfo, ObjectStorage, ObjectStream
from gorbusha.features.catalog.contracts.price_lists import PRICE_LIST_READER
from gorbusha.features.files.contracts import UPLOADS, ClaimedObject, UploadPurpose
from gorbusha.features.inventory.application.assortment import AssortmentFilters
from gorbusha.features.inventory.application.categories import StoreCategories
from gorbusha.features.inventory.application.imports import StoreProductImports
from gorbusha.features.inventory.application.products import StoreProducts
from gorbusha.features.inventory.contracts.prices import STORE_PRICE_LISTENER, ProductPriceChange
from gorbusha.features.inventory.domain.products import ProductPatch
from gorbusha.features.inventory.infrastructure.import_jobs import ImportJobs
from gorbusha.features.orders.contracts.inventory import STORE_PURCHASES
from gorbusha.features.orders.infrastructure.inventory_reader import STORE_PURCHASES_READER
from gorbusha.features.sales.contracts.inventory import STORE_SALES
from gorbusha.features.sales.infrastructure.inventory_reader import STORE_SALES_READER
from tests.features.catalog.intake_bench import code_reader
from tests.features.inventory.test_imports import Jobs, Tasks
from tests.features.inventory.test_products import seed
from tests.harness.database_access import DatabaseAccess


class Uploads:
    """Ready uploads of the test, each with its own filename and stored bytes."""

    def __init__(self) -> None:
        self.files: dict[uuid.UUID, tuple[str, bytes]] = {}

    def add(self, filename: str, content: str) -> uuid.UUID:
        upload_id = uuid.uuid4()
        self.files[upload_id] = (filename, content.encode())
        return upload_id

    async def claim(
        self, session: object, upload_id: uuid.UUID, purpose: UploadPurpose
    ) -> ClaimedObject:
        del session
        assert purpose is UploadPurpose.PRICE_LIST
        filename, data = self.files[upload_id]
        return ClaimedObject(
            upload_id=upload_id,
            object_key=f"transient/{upload_id}.csv",
            size_bytes=len(data),
            content_type="text/csv",
            filename=filename,
        )


class Objects:
    """The bucket holding each test upload's bytes."""

    def __init__(self, uploads: Uploads) -> None:
        self.uploads = uploads

    def open(self, key: str) -> AbstractAsyncContextManager[ObjectStream]:
        @asynccontextmanager
        async def streamed() -> AsyncIterator[ObjectStream]:
            upload_id = uuid.UUID(key.split("/", 1)[1].rsplit(".", 1)[0])
            filename, data = self.uploads.files[upload_id]
            yield _Stream(filename, data)

        return streamed()


class _Stream:
    def __init__(self, filename: str, data: bytes) -> None:
        self.filename = filename
        self.data = data

    @property
    def info(self) -> ObjectInfo:
        return ObjectInfo(self.filename, len(self.data), "etag", datetime.now(UTC), "text/csv")

    async def chunks(self, size: int) -> AsyncIterator[bytes]:
        del size
        yield self.data


class Listener:
    def __init__(self) -> None:
        self.seen: list[tuple[uuid.UUID, tuple[ProductPriceChange, ...]]] = []

    async def product_prices_changed(
        self, org_id: uuid.UUID, changes: tuple[ProductPriceChange, ...]
    ) -> None:
        self.seen.append((org_id, changes))


def service(
    db: DatabaseAccess, uploads: Uploads, listener: Listener | None = None
) -> tuple[StoreProductImports, StoreProducts, StoreCategories, Tasks]:
    directory = PortDirectory()
    bindings = [
        STORE_PURCHASES.bind(STORE_PURCHASES_READER),
        STORE_SALES.bind(STORE_SALES_READER),
        PRICE_LIST_READER.bind(code_reader()),
        cast("PortBinding[object]", UPLOADS.bind(uploads)),
    ]
    if listener is not None:
        bindings.append(STORE_PRICE_LISTENER.bind(listener))
    directory.install(bindings)
    tasks = Tasks()
    imports = StoreProductImports(
        db.transactions,
        directory,
        (cast("ObjectStorage", Objects(uploads)), ImportJobs(cast("Redis", Jobs()))),
        tasks,
    )
    return (
        imports,
        StoreProducts(db.transactions, directory),
        StoreCategories(db.transactions, directory),
        tasks,
    )


async def test_a_stored_price_list_imports_replaces_and_opens_its_goods(
    db: DatabaseAccess,
) -> None:
    store, _, _ = await seed(db)
    uploads = Uploads()
    listener = Listener()
    imports, products, categories, tasks = service(db, uploads, listener)
    await categories.create(store, "Смартфоны")
    await categories.create(store, "Премиум")

    first_upload = uploads.add(
        "Price 1.csv",
        "Наименование,Артикул,Закупка,Цена продажи,Остаток,Категория\n"
        "Phone,B-2,1000,1500,5,смартфоны\n"
        "Case,C-3,100,200,3,Аксессуары\n",
    )
    created = await imports.create_price_list(store, uuid.uuid4(), first_upload)
    assert (created.status, created.file_name, created.items_count) == (
        "processing",
        "Price 1.csv",
        0,
    )
    payload = tasks.sent[-1]
    assert (payload.price_list_id, payload.replace) == (created.id, False)
    await imports.run(payload)

    page = await products.list(store, AssortmentFilters())
    phone = next(item for item in page.items if item.sku == "B-2")
    assert phone.id is not None
    assert phone.category == "Смартфоны"
    await products.update(
        store,
        phone.id,
        ProductPatch(provided=frozenset({"category"}), category="Премиум"),
    )
    listed = await imports.list_price_lists(store)
    assert [(item.id, item.status, item.items_count) for item in listed] == [
        (created.id, "ready", 2)
    ]
    opened = await imports.read_price_list(store, created.id)
    assert {item.sku for item in opened.products} == {"B-2", "C-3"}

    second_upload = uploads.add(
        "Price 2.csv",
        "Наименование,Артикул,Закупка,Цена продажи,Остаток,Категория\n"
        "Phone new,B-2,1200,1800,7,Другое\n"
        "Tablet,D-4,2000,3000,2,аксессуары\n",
    )
    replaced = await imports.replace_price_list_file(store, uuid.uuid4(), created.id, second_upload)
    assert (replaced.status, replaced.file_name, replaced.items_count) == (
        "processing",
        "Price 2.csv",
        0,
    )
    payload = tasks.sent[-1]
    assert (payload.price_list_id, payload.replace) == (created.id, True)
    await imports.run(payload)

    page = await products.list(store, AssortmentFilters())
    by_sku = {item.sku: item for item in page.items}
    assert "C-3" not in by_sku
    assert by_sku["B-2"].name == "Phone new"
    assert by_sku["B-2"].category == "Премиум"
    assert (by_sku["B-2"].purchase_price, by_sku["B-2"].retail_price) == (
        Decimal("1200.00"),
        Decimal("1800.00"),
    )
    assert by_sku["D-4"].category == "Аксессуары"
    opened = await imports.read_price_list(store, created.id)
    assert (opened.price_list.status, opened.price_list.items_count) == ("ready", 2)
    assert {item.sku for item in opened.products} == {"B-2", "D-4"}
    assert listener.seen
    kept_categories = {item.name for item in await categories.list(store)}
    assert {"Смартфоны", "Премиум"} <= kept_categories


async def test_deleting_and_replacing_a_list_keeps_goods_shared_with_another(
    db: DatabaseAccess,
) -> None:
    store, _, _ = await seed(db)
    uploads = Uploads()
    imports, products, _, tasks = service(db, uploads)
    first = await imports.create_price_list(
        store,
        uuid.uuid4(),
        uploads.add(
            "First.csv",
            "Наименование,Артикул,Закупка,Цена продажи\nPhone,B-2,1000,1500\nCase,C-3,100,200\n",
        ),
    )
    await imports.run(tasks.sent[-1])
    second = await imports.create_price_list(
        store,
        uuid.uuid4(),
        uploads.add(
            "Second.csv",
            "Наименование,Артикул,Закупка,Цена продажи\nCase,C-3,110,210\nCable,E-5,50,90\n",
        ),
    )
    await imports.run(tasks.sent[-1])

    await imports.replace_price_list_file(
        store,
        uuid.uuid4(),
        first.id,
        uploads.add(
            "First new.csv",
            "Наименование,Артикул,Закупка,Цена продажи\nPhone,B-2,1200,1700\n",
        ),
    )
    await imports.run(tasks.sent[-1])
    page = await products.list(store, AssortmentFilters())
    assert {item.sku for item in page.items if item.source == "manual"} == {"B-2", "C-3", "E-5"}

    await imports.delete_price_list(store, first.id)
    page = await products.list(store, AssortmentFilters())
    assert {item.sku for item in page.items if item.source == "manual"} == {"C-3", "E-5"}
    assert [item.id for item in await imports.list_price_lists(store)] == [second.id]

    await imports.delete_price_list(store, second.id)
    page = await products.list(store, AssortmentFilters())
    assert {item.sku for item in page.items if item.source == "manual"} == set()


async def test_another_store_cannot_read_or_delete_the_price_list(
    db: DatabaseAccess,
) -> None:
    store, _, _ = await seed(db)
    uploads = Uploads()
    imports, _, _, tasks = service(db, uploads)
    created = await imports.create_price_list(
        store,
        uuid.uuid4(),
        uploads.add(
            "Price.csv",
            "Наименование,Артикул,Закупка,Цена продажи\nPhone,B-2,1000,1500\n",
        ),
    )
    await imports.run(tasks.sent[-1])

    other = uuid.uuid4()
    with pytest.raises(AppError) as missing:
        await imports.read_price_list(other, created.id)
    assert missing.value.code == "store_price_list_not_found"
    with pytest.raises(AppError) as refused:
        await imports.delete_price_list(other, created.id)
    assert refused.value.code == "store_price_list_not_found"
