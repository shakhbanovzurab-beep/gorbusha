"""Guards around reading uploaded Telegram Excel workbooks."""

import io
from typing import cast

import pytest
from openpyxl import Workbook
from openpyxl.worksheet.worksheet import Worksheet

from gorbusha.features.shop_bot.application.excel_export import HEADERS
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
