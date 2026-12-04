"""Export jobs and their files (G1.6c)."""

import io
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import cast

import pytest
from openpyxl import load_workbook

from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.storage.port import (
    Disposition,
    ObjectInfo,
    ObjectStorage,
    PresignedRequest,
)
from gorbusha.core.tasks.declaration import TaskDeclaration
from gorbusha.core.tasks.payloads import TaskPayload
from gorbusha.features.catalog.application.catalog_reads import (
    BestOfferFacts,
    CatalogRowFacts,
    OfferFacts,
)
from gorbusha.features.catalog.application.export_files import build_export
from gorbusha.features.catalog.application.exports import (
    CatalogExports,
    ExportDraft,
)
from gorbusha.features.catalog.application.importer import PriceListImporter
from gorbusha.features.catalog.application.tasks import BuildExportPayload
from gorbusha.features.catalog.contracts.events import PriceChanged, PriceListUpdated
from gorbusha.features.catalog.domain.imports import ParsedRow, ParseResult
from gorbusha.features.catalog.domain.places import OfferPlace, PlaceKind
from gorbusha.features.catalog.infrastructure.records import (
    PriceList,
    PriceListImport,
    Vendor,
)
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


class Storage:
    """A bucket in memory."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    async def put(self, key: str, body: bytes, *, content_type: str) -> ObjectInfo:
        del content_type
        self.files[key] = body
        return ObjectInfo(key, len(body), "etag", datetime.now(UTC))

    async def presign_get(
        self,
        key: str,
        *,
        filename: str,
        disposition: Disposition,
        content_type: str | None = None,
    ) -> PresignedRequest:
        del filename, disposition, content_type
        return PresignedRequest(
            method="GET",
            url=f"https://bucket.example/{key}",
            headers={},
            expires_at=datetime.now(UTC) + timedelta(minutes=15),
        )

    async def list_objects(self, prefix: str) -> AsyncIterator[ObjectInfo]:
        for key, body in list(self.files.items()):
            if key.startswith(prefix):
                yield ObjectInfo(key, len(body), "etag", datetime.now(UTC))

    async def delete_many(self, keys: list[str]) -> None:
        for key in keys:
            self.files.pop(key, None)


class Tasks:
    def __init__(self) -> None:
        self.payloads: list[BuildExportPayload] = []

    async def send[P: TaskPayload](self, task: TaskDeclaration[P], payload: P) -> str:
        assert task.name == "catalog.build_export"
        assert isinstance(payload, BuildExportPayload)
        self.payloads.append(payload)
        return "task-1"


def row(  # noqa: PLR0913, PLR0917 — one argument per parsed column of the fixture
    name: str, brand: str, price: str, sku: str, stock: int, country: str | None = None
) -> ParsedRow:
    return ParsedRow(
        row=2,
        name=name,
        brand=brand,
        sku=sku,
        price=Decimal(price),
        stock=stock,
        currency="RUB",
        storage=None,
        place=None if country is None else OfferPlace(PlaceKind.COUNTRY, code=country),
    )


async def seed(homes: DatabaseAccess) -> tuple[uuid.UUID, uuid.UUID]:
    org, user, vendor, price_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    async with homes.transactions.begin(TenancyScope(Home.RU, user, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"export-{org.hex[:8]}",
                name="Export",
                kind="supplier",
                created_by=user,
            )
        )
        await session.flush()
        session.add(
            Membership(
                id=uuid.uuid4(),
                org_id=org,
                user_id=user,
                role="owner",
                job_title="head",
            )
        )
        session.add(Vendor(id=vendor, org_id=org, name="Vendor", normalized_name="vendor"))
        await session.flush()
        session.add(
            PriceList(
                id=price_id,
                org_id=org,
                vendor_id=vendor,
                kind="price",
                file_name="price.csv",
                file_key=str(price_id),
                file_size=10,
                status="processing",
                uploaded_at=datetime.now(UTC),
            )
        )
        session.add(
            PriceListImport(
                id=uuid.uuid4(), org_id=org, price_list_id=price_id, status="processing"
            )
        )
    await PriceListImporter(
        homes.transactions, {}, EventOutbox(EventTypes([PriceListUpdated, PriceChanged]))
    )._write(
        Home.RU,
        org,
        price_id,
        ParseResult(
            (
                row("iPhone 15", "Apple", "1000", "IPHONE", 5, "IN"),
                row("AirPods Pro", "Apple", "200", "AIRPODS", 10, "US"),
            ),
            (),
        ),
    )
    return user, org


async def test_a_csv_export_is_built_and_signed(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    user, org = await seed(homes)
    storage, tasks = Storage(), Tasks()
    exports = CatalogExports(
        homes.transactions, cast("dict[Home, ObjectStorage]", {Home.RU: storage}), tasks
    )

    created = await exports.create(
        Home.RU,
        org,
        user,
        ExportDraft("all", "csv", ("name", "sale", "stock")),
    )
    assert created.state == "queued"
    assert tasks.payloads[-1].export_id == created.id

    await exports.run(Home.RU, org, user, created.id)
    ready = await exports.status(Home.RU, org, user, created.id)

    assert ready.state == "ready"
    assert ready.download_url is not None
    body = await only_file(storage)
    assert "Название" in body
    assert "iPhone 15" in body


async def only_file(storage: Storage) -> str:
    [body] = storage.files.values()
    return body.decode("utf-8-sig")


async def test_a_selected_export_contains_only_its_product(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user, org = await seed(homes)
    storage = Storage()
    exports = CatalogExports(
        homes.transactions, cast("dict[Home, ObjectStorage]", {Home.RU: storage}), Tasks()
    )
    created = await exports.create(
        Home.RU,
        org,
        user,
        ExportDraft(
            "selected",
            "md",
            ("name", "supplier"),
            keys=("Apple|iphone 15",),
        ),
    )

    await exports.run(Home.RU, org, user, created.id)
    [body] = storage.files.values()
    text = body.decode()

    assert "iPhone 15" in text
    assert "AirPods" not in text


async def test_an_xlsx_export_lists_every_supplier_and_country(
    homes: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user, org = await seed(homes)
    storage = Storage()
    exports = CatalogExports(
        homes.transactions, cast("dict[Home, ObjectStorage]", {Home.RU: storage}), Tasks()
    )
    created = await exports.create(
        Home.RU,
        org,
        user,
        ExportDraft("all", "xlsx", ("name", "supplier", "country")),
    )

    await exports.run(Home.RU, org, user, created.id)
    [body] = storage.files.values()
    workbook = load_workbook(io.BytesIO(body))

    catalogue = list(workbook["Catalogue"].iter_rows(values_only=True))
    assert catalogue[0] == ("Название", "Поставщик", "Страна")
    assert len(catalogue) == 3
    assert {row[1] for row in catalogue[1:]} == {"Vendor"}
    assert {row[2] for row in catalogue[1:]} == {"IN", "US"}


def test_an_xlsx_export_writes_one_line_per_offer() -> None:
    [row] = await_rows()
    offers = (
        OfferFacts(
            id=uuid.uuid4(),
            vendor_id=uuid.uuid4(),
            vendor="Supplier A",
            price=Decimal("1000"),
            currency="RUB",
            stock=5,
            sku="A-IPHONE",
            country="JP",
            category_emoji=None,
            place_key="country:JP",
            price_list_id=uuid.uuid4(),
            uploaded_at=datetime.now(UTC),
            sale=Decimal("1200"),
            margin=Decimal("200"),
            margin_percent=Decimal("20"),
        ),
        OfferFacts(
            id=uuid.uuid4(),
            vendor_id=uuid.uuid4(),
            vendor="Supplier B",
            price=Decimal("900"),
            currency="RUB",
            stock=0,
            sku="B-IPHONE",
            country="AE",
            category_emoji=None,
            place_key="country:AE",
            price_list_id=uuid.uuid4(),
            uploaded_at=datetime.now(UTC),
            sale=Decimal("1080"),
            margin=Decimal("180"),
            margin_percent=Decimal("20"),
        ),
    )

    data, _, _ = build_export(
        "xlsx",
        ("name", "supplier", "country", "purchase", "sale", "margin"),
        (row,),
        {row.key: offers},
    )
    workbook = load_workbook(io.BytesIO(data))
    catalogue = list(workbook["Catalogue"].iter_rows(values_only=True))

    assert catalogue[0] == ("Название", "Поставщик", "Страна", "Закупка", "Цена продажи", "Маржа")
    assert [row[1] for row in catalogue[1:]] == ["Supplier A", "Supplier B"]
    assert [row[2] for row in catalogue[1:]] == ["JP", "AE"]
    assert [row[3] for row in catalogue[1:]] == [1000.0, 900.0]
    assert [row[4] for row in catalogue[1:]] == [1200.0, 1080.0]


async def test_a_pdf_export_is_refused_for_now(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    user, org = await seed(homes)
    exports = CatalogExports(
        homes.transactions,
        cast("dict[Home, ObjectStorage]", {Home.RU: Storage()}),
        Tasks(),
    )

    with pytest.raises(AppError) as raised:
        await exports.create(Home.RU, org, user, ExportDraft("all", "pdf", ("name",)))

    assert raised.value.code == "export_format_unsupported"


async def test_another_member_cannot_read_the_job(homes: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    user, org = await seed(homes)
    exports = CatalogExports(
        homes.transactions,
        cast("dict[Home, ObjectStorage]", {Home.RU: Storage()}),
        Tasks(),
    )
    created = await exports.create(Home.RU, org, user, ExportDraft("all", "csv", ("name",)))

    with pytest.raises(AppError) as raised:
        await exports.status(Home.RU, org, uuid.uuid4(), created.id)

    assert raised.value.code == "export_not_found"


async def test_the_file_builders_produce_openable_formats() -> None:
    rows = await_rows()
    md, _, _ = build_export("md", ("name", "sale"), rows)
    xlsx, _, _ = build_export("xlsx", ("name", "sale"), rows)
    csv, _, _ = build_export("csv", ("name", "sale"), rows)

    assert b"|" in md
    assert xlsx.startswith(b"PK")
    assert csv.startswith(b"\xef\xbb\xbf")


def await_rows() -> tuple[CatalogRowFacts, ...]:
    return (
        CatalogRowFacts(
            key="Apple|iphone 15",
            name="iPhone 15",
            brand="Apple",
            storage=None,
            color=None,
            category="phones",
            preferred_price_list_id=None,
            preferred_place=None,
            country_preferences={},
            offers_count=1,
            overlap_vendors=1,
            best_offer=BestOfferFacts(
                id=uuid.uuid4(),
                price_list_id=uuid.uuid4(),
                vendor_id=uuid.uuid4(),
                vendor="Vendor",
                country=None,
                category_emoji=None,
                place_key="none",
                price=Decimal("1000"),
                stock=5,
                sku="IPHONE",
                uploaded_at=datetime.now(UTC),
            ),
            purchase=Decimal("1000"),
            sale=Decimal("1200"),
            margin=Decimal("200"),
            margin_percent=Decimal("20"),
            markup_kind="percent",
            markup_value=Decimal("20"),
            markup_source="none",
            stock=5,
            updated_at=datetime.now(UTC),
        ),
    )
