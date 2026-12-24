"""Export jobs and their files (G1.6c)."""

import io
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import cast

import pytest
from openpyxl import load_workbook

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.catalog.application.catalog_facts import OfferFacts
from gorbusha.features.catalog.application.catalog_query import CatalogFilters, CatalogSort
from gorbusha.features.catalog.application.catalog_reads import CatalogReads
from gorbusha.features.catalog.application.export_files import build_export
from gorbusha.features.catalog.application.export_lines import ExportLine, export_lines
from gorbusha.features.catalog.application.exports import CatalogExports, ExportDraft
from tests.features.catalog.export_bench import (
    Storage,
    Tasks,
    await_rows,
    only_file,
    row,
    seed,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot


async def test_a_csv_export_is_built_and_signed(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    user, org = await seed(db)
    storage, tasks = Storage(), Tasks()
    exports = CatalogExports(db.transactions, cast("ObjectStorage", storage), tasks)

    created = await exports.create(
        org,
        user,
        ExportDraft("all", "csv", ("name", "sale", "stock")),
    )
    assert created.state == "queued"
    assert tasks.payloads[-1].export_id == created.id

    await exports.run(org, user, created.id)
    ready = await exports.status(org, user, created.id)

    assert ready.state == "ready"
    assert ready.download_url is not None
    body = await only_file(storage)
    assert "Название" in body
    assert "iPhone 15" in body


async def test_a_selected_export_contains_only_its_product(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user, org = await seed(db)
    storage = Storage()
    exports = CatalogExports(db.transactions, cast("ObjectStorage", storage), Tasks())
    created = await exports.create(
        org,
        user,
        ExportDraft(
            "selected",
            "md",
            ("name", "supplier"),
            keys=("Apple|iphone 15",),
        ),
    )

    await exports.run(org, user, created.id)
    [body] = storage.files.values()
    text = body.decode()

    assert "iPhone 15" in text
    assert "AirPods" not in text


async def test_an_xlsx_export_lists_every_supplier_and_country(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user, org = await seed(db)
    storage = Storage()
    exports = CatalogExports(db.transactions, cast("ObjectStorage", storage), Tasks())
    created = await exports.create(
        org,
        user,
        ExportDraft("all", "xlsx", ("name", "supplier", "country")),
    )

    await exports.run(org, user, created.id)
    [body] = storage.files.values()
    workbook = load_workbook(io.BytesIO(body))

    catalogue = list(workbook["Catalogue"].iter_rows(values_only=True))
    assert catalogue[0] == ("Название", "Поставщик", "Страна")
    assert len(catalogue) == 3
    assert {row[1] for row in catalogue[1:]} == {"Vendor"}
    assert {row[2] for row in catalogue[1:]} == {"IN", "US"}


def test_an_xlsx_export_writes_one_line_per_offer() -> None:
    [facts] = await_rows()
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
        export_lines((facts,), {facts.key: offers}, CatalogSort.NAME),
    )
    workbook = load_workbook(io.BytesIO(data))
    catalogue = list(workbook["Catalogue"].iter_rows(values_only=True))

    assert catalogue[0] == ("Название", "Поставщик", "Страна", "Закупка", "Цена продажи", "Маржа")
    assert [row[1] for row in catalogue[1:]] == ["Supplier A", "Supplier B"]
    assert [row[2] for row in catalogue[1:]] == ["JP", "AE"]
    assert [row[3] for row in catalogue[1:]] == [1000.0, 900.0]
    assert [row[4] for row in catalogue[1:]] == [1200.0, 1080.0]


async def test_a_pdf_export_is_refused_for_now(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    user, org = await seed(db)
    exports = CatalogExports(
        db.transactions,
        cast("ObjectStorage", Storage()),
        Tasks(),
    )

    with pytest.raises(AppError) as raised:
        await exports.create(org, user, ExportDraft("all", "pdf", ("name",)))

    assert raised.value.code == "export_format_unsupported"


async def test_another_member_cannot_read_the_job(db: DatabaseAccess, run_slot: RunSlot) -> None:
    del run_slot
    user, org = await seed(db)
    exports = CatalogExports(
        db.transactions,
        cast("ObjectStorage", Storage()),
        Tasks(),
    )
    created = await exports.create(org, user, ExportDraft("all", "csv", ("name",)))

    with pytest.raises(AppError) as raised:
        await exports.status(org, uuid.uuid4(), created.id)

    assert raised.value.code == "export_not_found"


async def test_the_file_builders_produce_openable_formats() -> None:
    [facts] = await_rows()
    best = facts.best_offer
    offer = OfferFacts(
        best.id, best.vendor_id, best.vendor, best.price, "RUB", best.stock, best.sku,
        best.country, best.category_emoji, best.place_key, best.price_list_id, best.uploaded_at,
    )  # fmt: skip
    lines = (ExportLine(facts, offer),)
    md, _, _ = build_export("md", ("name", "sale"), lines)
    xlsx, _, _ = build_export("xlsx", ("name", "sale"), lines)
    csv, _, _ = build_export("csv", ("name", "sale"), lines)

    assert b"|" in md
    assert xlsx.startswith(b"PK")
    assert csv.startswith(b"\xef\xbb\xbf")


async def _csv_of(
    db: DatabaseAccess, ids: tuple[uuid.UUID, uuid.UUID], draft: ExportDraft
) -> list[str]:
    """The SKUs of the built file, in its order."""
    user, org = ids
    storage = Storage()
    exports = CatalogExports(db.transactions, cast("ObjectStorage", storage), Tasks())
    created = await exports.create(org, user, draft)
    await exports.run(org, user, created.id)
    return (await only_file(storage)).splitlines()[1:]


async def test_a_file_repeats_the_positions_the_cabinet_lists(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    """Every offer is a line; the toolbar's price, stock and words judge the offer itself."""
    del run_slot
    user, org = await seed(
        db,
        row("iPhone 15", "Apple", "1000", "IN-15", 5, "IN"),
        row("iPhone 15", "Apple", "1300", "JP-15", 0, "JP"),
        row("AirPods Pro", "Apple", "200", "AIRPODS", 10, "US"),
    )
    ids, sku = (user, org), ("sku",)
    assert await _csv_of(db, ids, ExportDraft("all", "csv", sku)) == ["AIRPODS", "IN-15", "JP-15"]
    dear: dict[str, object] = {"min_price": 1200}
    assert await _csv_of(db, ids, ExportDraft("filtered", "csv", sku, filters=dear)) == ["JP-15"]
    empty: dict[str, object] = {"stock": "out"}
    assert await _csv_of(db, ids, ExportDraft("filtered", "csv", sku, filters=empty)) == ["JP-15"]
    words: dict[str, object] = {"query": "jp-15"}
    assert await _csv_of(db, ids, ExportDraft("filtered", "csv", sku, filters=words)) == ["JP-15"]
    order: dict[str, object] = {"sort": "price-desc"}
    assert await _csv_of(db, ids, ExportDraft("filtered", "csv", sku, filters=order)) == [
        "JP-15",
        "IN-15",
        "AIRPODS",
    ]


async def test_a_chosen_position_leaves_the_product_s_others_out(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    user, org = await seed(
        db,
        row("iPhone 15", "Apple", "1000", "IN-15", 5, "IN"),
        row("iPhone 15", "Apple", "1300", "JP-15", 0, "JP"),
    )
    [facts] = await CatalogReads(db.transactions).all_rows(org, CatalogFilters())
    offers = await CatalogReads(db.transactions).offers_for_keys(org, [facts.key])
    chosen = next(offer.id for offer in offers[facts.key] if offer.sku == "JP-15")
    draft = ExportDraft("selected", "csv", ("sku",), keys=(facts.key,), offers=(chosen,))
    assert await _csv_of(db, (user, org), draft) == ["JP-15"]
