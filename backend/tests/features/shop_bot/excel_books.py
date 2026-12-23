"""Reading and filling the showcase's Excel workbook the way a store does it."""

import io

from openpyxl.workbook.workbook import Workbook
from openpyxl.worksheet.worksheet import Worksheet


def find_row(book: Workbook, sku: str) -> tuple[Worksheet, int]:
    for sheet in book.worksheets:
        for row in range(2, sheet.max_row + 1):
            if sheet.cell(row, 3).value == sku:
                return sheet, row
    raise AssertionError(f"SKU {sku} not found in workbook")


def save(book: Workbook) -> bytes:
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def skus_by_sheet(book: Workbook, name: str) -> set[str]:
    sheet = book[name]
    return {str(sheet.cell(row, 3).value) for row in range(2, sheet.max_row + 1)}


def mark(book: Workbook, sku: str, sign: str, quantity: int | str) -> None:
    sheet, row = find_row(book, sku)
    sheet.cell(row, 1).value = sign
    sheet.cell(row, 2).value = quantity
