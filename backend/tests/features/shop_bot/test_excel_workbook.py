"""Guards around reading uploaded Telegram Excel workbooks."""

import io
from decimal import Decimal
from typing import cast

import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.worksheet.worksheet import Worksheet

from gorbusha.features.shop_bot.application.catalog import ShopProduct
from gorbusha.features.shop_bot.application.excel_export import HEADERS, build_export_workbook
from gorbusha.features.shop_bot.application.excel_import import ExcelFileError, parse_workbook


def _save(book: Workbook) -> bytes:
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def test_parse_workbook_rejects_foreign_files() -> None:
    with pytest.raises(ExcelFileError):
        parse_workbook(b"not a workbook")
    workbook = Workbook()
    cast("Worksheet", workbook.active).append(["name", "price"])
    with pytest.raises(ExcelFileError):
        parse_workbook(_save(workbook))


def test_parse_workbook_reports_bad_quantities() -> None:
    workbook = Workbook()
    sheet = cast("Worksheet", workbook.active)
    sheet.append(list(HEADERS))
    sheet.append(["✓", "много", "A-1", "Phone", "Apple", "", "", "", 1000, 5])
    rows = parse_workbook(_save(workbook))

    assert len(rows) == 1
    assert rows[0].problem == "Укажите целое количество от 1 до 9999."


def test_every_sheet_is_a_light_1_table_with_all_borders() -> None:
    products = (
        _product("p1", "iPhone 15", "A-1", "Apple"),
        _product("p2", "Galaxy S26", "A-2", "Samsung"),
    )
    book = load_workbook(io.BytesIO(build_export_workbook(products)))

    names = []
    for sheet in book.worksheets:
        (table,) = sheet.tables.values()
        names.append(table.displayName)
        assert table.ref == f"A1:K{sheet.max_row}"
        assert table.tableStyleInfo is not None
        assert table.tableStyleInfo.name == "TableStyleLight1"
        assert table.tableStyleInfo.showRowStripes
        for row in sheet.iter_rows(min_row=1, max_row=sheet.max_row, max_col=len(HEADERS)):
            for cell in row:
                sides = (cell.border.left, cell.border.right, cell.border.top, cell.border.bottom)
                assert all(side is not None and side.style == "thin" for side in sides)
    assert len(set(names)) == len(names) == 2


def test_an_empty_catalogue_is_still_a_valid_table_and_reads_back_empty() -> None:
    data = build_export_workbook(())
    sheet = load_workbook(io.BytesIO(data)).worksheets[0]

    assert sheet.tables[next(iter(sheet.tables))].ref == "A1:K2"
    assert parse_workbook(data) == ()


def _product(ref: str, name: str, sku: str, brand: str) -> ShopProduct:
    return ShopProduct(ref, name, sku, brand, "Смартфоны", Decimal(1000), 5, "RUB")
