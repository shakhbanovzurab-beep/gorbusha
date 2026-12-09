"""Store price-list parsing and bulk import into the store assortment (2026-12-08)."""

import uuid
from collections.abc import AsyncIterator, Mapping
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from datetime import UTC, datetime
from decimal import Decimal
from typing import cast

from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.port import ObjectInfo, ObjectStorage, ObjectStream
from gorbusha.features.files.contracts import UPLOADS, ClaimedObject, UploadPurpose
from gorbusha.features.inventory.application.assortment import AssortmentFilters
from gorbusha.features.inventory.application.imports import StoreProductImports
from gorbusha.features.inventory.application.products import StoreProducts
from gorbusha.features.inventory.domain.imports import SourceSheet, parse_product_sheets
from gorbusha.features.orders.contracts.inventory import STORE_PURCHASES
from gorbusha.features.orders.infrastructure.inventory_reader import STORE_PURCHASES_READER
from gorbusha.features.sales.contracts.inventory import STORE_SALES
from gorbusha.features.sales.infrastructure.inventory_reader import STORE_SALES_READER
from tests.features.inventory.test_products import seed
from tests.harness.database_access import DatabaseAccess


def services(homes: DatabaseAccess) -> tuple[StoreProductImports, StoreProducts]:
    directory = PortDirectory()
    directory.install(
        [
            STORE_PURCHASES.bind(STORE_PURCHASES_READER),
            STORE_SALES.bind(STORE_SALES_READER),
        ]
    )
    imports = StoreProductImports(homes.transactions, directory, {})
    return imports, StoreProducts(homes.transactions, directory)


def test_the_parser_reads_russian_headers_and_both_prices() -> None:
    outcome = parse_product_sheets(
        (
            SourceSheet(
                "Прайс",
                (
                    ("Наименование", "Артикул", "Закупка", "Цена продажи", "Остаток"),
                    ("Phone", "P-1", "1 000,50", "1 500", "3"),
                    ("Case", "", "200", "", "есть"),
                    ("", "X-1", "100", "200", "1"),
                ),
            ),
        )
    )

    first, second = outcome.rows
    assert (first.name, first.sku, first.stock) == ("Phone", "P-1", 3)
    assert (first.purchase_price, first.retail_price) == (
        Decimal("1000.50"),
        Decimal("1500.00"),
    )
    assert second.name == "Case"
    assert second.sku.startswith("AUTO-")
    assert (second.retail_price, second.stock) == (None, 1)
    assert outcome.skipped == 1
    assert outcome.problems[0].code == "name_required"


def test_a_generic_price_is_the_purchase_price_and_stock_may_stand_alone() -> None:
    generic = parse_product_sheets((SourceSheet("Sheet1", (("Товар", "Цена"), ("Phone", "999"))),))
    stock_only = parse_product_sheets(
        (SourceSheet("Sheet1", (("Товар", "Количество"), ("Phone", "12"))),)
    )

    assert generic.rows[0].purchase_price == Decimal("999.00")
    assert stock_only.rows[0].purchase_price is None
    assert stock_only.rows[0].stock == 12


def test_a_brand_block_sheet_without_a_header_is_read_from_offers() -> None:
    outcome = parse_product_sheets(
        (
            SourceSheet(
                "Apple",
                (
                    ("iPhone 15 128Gb Black",),
                    ("18 Nov 🇮🇳 52050",),
                    ("18 Nov 🇦🇪 53000",),
                    ("iPhone 15 128Gb Blue",),
                    ("18 Nov 🇮🇳 51850",),
                ),
            ),
        )
    )

    black, blue = outcome.rows
    assert (black.name, black.purchase_price, black.category) == (
        "iPhone 15 128Gb Black",
        Decimal("52050.00"),
        "Apple",
    )
    assert (black.memory, black.color, black.country) == ("128 ГБ", "Black", "Индия")
    assert (blue.name, blue.purchase_price) == ("iPhone 15 128Gb Blue", Decimal("51850.00"))
    assert black.sku.startswith("AUTO-")


def test_common_header_variants_and_currency_suffixes_are_read() -> None:
    outcome = parse_product_sheets(
        (
            SourceSheet(
                "Прайс",
                (
                    (
                        "Наименование товара",
                        "Артикул",
                        "Цена, руб.",
                        "Кол-во на складе",
                        "Память",
                        "Цвет",
                        "Страна",
                    ),
                    ("Phone", "P-1", "12 345,67 руб.", "7", "256 ГБ", "Чёрный", "Китай"),
                ),
            ),
        )
    )

    assert outcome.fatal is None
    row = outcome.rows[0]
    assert (row.purchase_price, row.stock) == (Decimal("12345.67"), 7)
    assert (row.memory, row.color, row.country) == ("256 ГБ", "Чёрный", "Китай")


def test_a_sheet_without_a_product_header_is_fatal() -> None:
    outcome = parse_product_sheets((SourceSheet("Sheet1", (("Что-то", "Другое"), ("1", "2"))),))
    assert outcome.fatal == "no_header"
    assert outcome.rows == ()


async def test_an_import_creates_updates_and_skips_bought_and_duplicate_rows(
    homes: DatabaseAccess,
) -> None:
    store, _, _ = await seed(homes)
    imports, products = services(homes)
    first = await imports.import_bytes(
        Home.RU,
        store,
        "price.csv",
        "text/csv",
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
    page = await products.list(Home.RU, store, AssortmentFilters())
    case = next(item for item in page.items if item.sku == "B-2")
    assert (case.name, case.stock, case.purchase_price, case.retail_price) == (
        "Case",
        3,
        Decimal("100.00"),
        Decimal("200.00"),
    )

    second = await imports.import_bytes(
        Home.RU,
        store,
        "price.csv",
        "text/csv",
        _csv(
            (
                "Наименование,Артикул,Закупка,Цена продажи",
                "Case updated,B-2,120,,7",
                "Cable,C-3,55,95,",
            )
        ),
    )
    page = await products.list(Home.RU, store, AssortmentFilters())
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
    """One home's bucket holding the uploaded bytes."""

    def __init__(self, data: bytes) -> None:
        self.data = data

    def open(self, key: str) -> AbstractAsyncContextManager[ObjectStream]:
        del key

        @asynccontextmanager
        async def streamed() -> AsyncIterator[ObjectStream]:
            yield Stream(self.data)

        return streamed()


async def test_an_upload_is_claimed_and_parsed_into_manual_products(
    homes: DatabaseAccess,
) -> None:
    store, _, _ = await seed(homes)
    upload = uuid.uuid4()
    directory = PortDirectory()
    directory.install(
        [
            STORE_PURCHASES.bind(STORE_PURCHASES_READER),
            STORE_SALES.bind(STORE_SALES_READER),
            UPLOADS.bind(Uploads(upload)),
        ]
    )
    data = _csv(("Наименование,Артикул,Цена,Остаток", "Imported,B-2,100,4"))
    imports = StoreProductImports(
        homes.transactions, directory, cast(Mapping[Home, ObjectStorage], {Home.RU: Objects(data)})
    )

    summary = await imports.from_upload(Home.RU, store, uuid.uuid4(), upload)

    assert (summary.created, summary.updated, summary.skipped) == (1, 0, 0)


async def test_a_generated_sku_updates_a_manual_product_by_name(homes: DatabaseAccess) -> None:
    store, _, _ = await seed(homes)
    imports, products = services(homes)
    await imports.import_bytes(
        Home.RU,
        store,
        "price.csv",
        "text/csv",
        _csv(("Наименование,Артикул,Цена", "Case,B-2,100")),
    )

    summary = await imports.import_bytes(
        Home.RU,
        store,
        "price.csv",
        "text/csv",
        _csv(("Наименование,Цена", "Case,300")),
    )
    page = await products.list(Home.RU, store, AssortmentFilters())
    cases = [item for item in page.items if item.name == "Case"]

    assert (summary.created, summary.updated) == (0, 1)
    assert len(cases) == 1
    assert (cases[0].sku, cases[0].purchase_price) == ("B-2", Decimal("300.00"))


async def test_an_import_keeps_memory_colour_and_country(homes: DatabaseAccess) -> None:
    store, _, _ = await seed(homes)
    imports, products = services(homes)
    await imports.import_bytes(
        Home.RU,
        store,
        "price.csv",
        "text/csv",
        _csv(
            (
                "Наименование,Артикул,Закупка,Память,Цвет,Страна,Категория",
                "QA Phone,QA-1,1000,256 ГБ,Синий,Китай,QA",
            )
        ),
    )
    page = await products.list(Home.RU, store, AssortmentFilters())

    found = next(item for item in page.items if item.sku == "QA-1")
    assert (found.memory, found.color, found.country) == ("256 ГБ", "Синий", "Китай")


async def test_an_unrelated_store_sees_no_imported_rows(homes: DatabaseAccess) -> None:
    store, _, _ = await seed(homes)
    imports, products = services(homes)
    await imports.import_bytes(
        Home.RU,
        store,
        "price.csv",
        "text/csv",
        _csv(("Наименование,Артикул,Цена", "Phone,B-2,100")),
    )

    other = await products.list(Home.RU, uuid.uuid4(), AssortmentFilters())
    assert all(item.sku != "B-2" for item in other.items)


def _csv(lines: tuple[str, ...]) -> bytes:
    return ("\n".join(lines) + "\n").encode()
