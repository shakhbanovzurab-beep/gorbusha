"""Reading a 1C export and keeping the supplier's own groups (ADR 0128)."""

import io
import uuid
import zipfile
from collections.abc import Mapping
from decimal import Decimal

import pytest
import sqlalchemy as sa

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.domain.price_intake.enums import PriceType
from gorbusha.features.catalog.domain.price_intake.ports import WorkbookReadError
from gorbusha.features.catalog.infrastructure.price_intake.commerceml import (
    MAX_XML,
    CommerceMlReader,
)
from gorbusha.features.catalog.infrastructure.records import CatalogProduct
from gorbusha.features.catalog.infrastructure.supplier_group_records import CatalogSupplierGroup
from tests.features.catalog.test_import_run import importer, seed
from tests.harness.database_access import DatabaseAccess

HEAD = '<?xml version="1.0" encoding="UTF-8"?><КоммерческаяИнформация ВерсияСхемы="2.05">'
TAIL = "</КоммерческаяИнформация>"
CATALOGUE = """<Классификатор><Группы><Группа><Ид>g1</Ид><Наименование>Техника</Наименование>
<Группы><Группа><Ид>g2</Ид><Наименование>{group}</Наименование></Группа></Группы>
</Группа></Группы></Классификатор>
<Каталог><Товары><Товар><Ид>p1</Ид><Артикул>A-1</Артикул>
<Наименование>iPhone 18 Pro 256GB</Наименование><Группы><Ид>g2</Ид></Группы>
<Изготовитель><Наименование>Apple</Наименование></Изготовитель></Товар></Товары></Каталог>"""
OFFERS = """<ПакетПредложений><ТипыЦен>
<ТипЦены><Ид>w</Ид><Наименование>Оптовая</Наименование><Валюта>руб.</Валюта></ТипЦены>
<ТипЦены><Ид>r</Ид><Наименование>Розничная</Наименование><Валюта>руб</Валюта></ТипЦены></ТипыЦен>
<Предложения><Предложение><Ид>p1#black</Ид>
<Наименование>iPhone 18 Pro 256GB Black</Наименование>
<Цены><Цена><ИдТипаЦены>w</ИдТипаЦены><ЦенаЗаЕдиницу>100000.50</ЦенаЗаЕдиницу></Цена>
<Цена><ИдТипаЦены>r</ИдТипаЦены><ЦенаЗаЕдиницу>120000</ЦенаЗаЕдиницу></Цена></Цены>
<Склад ИдСклада="1" КоличествоНаСкладе="3"/><Склад ИдСклада="2" КоличествоНаСкладе="4"/>
</Предложение>
<Предложение><Ид>p1#silver</Ид><Количество>0</Количество></Предложение>
</Предложения></ПакетПредложений>"""


def export(group: str = "Смартфоны Apple") -> str:
    return f"{HEAD}{CATALOGUE.format(group=group)}{OFFERS}{TAIL}"


def packed(files: Mapping[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return buffer.getvalue()


@pytest.mark.parametrize(
    "data",
    [
        export().encode(),
        export().replace("UTF-8", "windows-1251").encode("cp1251"),
        packed(
            {
                "import.xml": f"{HEAD}{CATALOGUE.format(group='Смартфоны Apple')}{TAIL}",
                "offers.xml": f"{HEAD}{OFFERS}{TAIL}",
            }
        ),
    ],
    ids=["one file", "windows-1251", "zip"],
)
def test_goods_prices_stock_and_groups_are_joined_by_the_ids_of_1c(data: bytes) -> None:
    sheet = CommerceMlReader().read(data)
    assert sheet is not None
    black = [row for row in sheet.rows if row.raw_name.endswith("Black")]
    prices = {row.price_type: row.price for row in black}
    assert prices[PriceType.RETAIL] == Decimal(120000)
    assert Decimal("100000.50") in prices.values()
    assert {row.stock_qty for row in black} == {7}
    assert {(row.brand, row.sku) for row in black} == {("Apple", "A-1")}
    assert black[0].raw_payload["group_path"] == ["Техника", "Смартфоны Apple"]
    # У варианта своё название не выгружено: он называется как товар.
    silver = [row for row in sheet.rows if row not in black]
    assert [(row.raw_name, row.price, row.stock_qty) for row in silver] == [
        ("iPhone 18 Pro 256GB", None, 0)
    ]


@pytest.mark.parametrize(
    "data",
    [b"name;price\nA;1\n", b"<html></html>", packed({"[Content_Types].xml": export()})],
)
def test_another_file_is_left_to_the_other_readers(data: bytes) -> None:
    assert CommerceMlReader().read(data) is None


def test_an_unsafe_a_broken_and_a_huge_export_are_refused() -> None:
    entity = '<?xml version="1.0"?><!DOCTYPE a [<!ENTITY x "y">]>'
    unsafe = f"{entity}<КоммерческаяИнформация>&x;</КоммерческаяИнформация>".encode()
    huge = export().encode() + b" " * MAX_XML
    for data, code in (
        (unsafe, "unreadable_file"),
        (export().encode()[:-20], "unreadable_file"),
        (huge, "too_large"),
    ):
        with pytest.raises(WorkbookReadError) as refused:
            CommerceMlReader().read(data)
        assert refused.value.code == code


async def test_an_import_keeps_the_supplier_s_group_by_its_id(db: DatabaseAccess) -> None:
    org, price_id = await seed(db, "import.xml")
    await importer(db, export().encode()).run(org, price_id, "k")
    first = await _groups(db, org)
    assert [path for _, _, path in first] == [["Техника", "Смартфоны Apple"]]
    assert first[0][1] == "g2"

    # Группу переименовали в 1С: это та же группа, товар остаётся в ней.
    again = await _another_list(db, org)
    await importer(db, export("Телефоны").encode()).run(org, again, "k")
    second = await _groups(db, org)
    assert [(group, path) for group, _, path in second] == [(first[0][0], ["Техника", "Телефоны"])]
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        filed = set(await session.scalars(sa.select(CatalogProduct.supplier_group_id)))
    assert filed == {first[0][0]}


async def _groups(db: DatabaseAccess, org: uuid.UUID) -> list[tuple[uuid.UUID, str, list[str]]]:
    async with db.transactions.begin(TenancyScope(org_id=org), read_only=True) as session:
        rows = await session.scalars(sa.select(CatalogSupplierGroup))
        return [(row.id, row.external_id, list(row.path)) for row in rows]


async def _another_list(db: DatabaseAccess, org: uuid.UUID) -> uuid.UUID:
    """A second upload of the same supplier and vendor."""
    price_id = uuid.uuid4()
    async with db.transactions.begin(TenancyScope(org_id=org)) as session:
        await session.execute(
            sa.text(
                "INSERT INTO price_lists (id, org_id, vendor_id, kind, file_name, file_key,"
                " file_size, status, uploaded_at) SELECT :id, org_id, vendor_id, kind, file_name,"
                " file_key, file_size, 'processing', now() FROM price_lists LIMIT 1"
            ),
            {"id": price_id},
        )
    return price_id
