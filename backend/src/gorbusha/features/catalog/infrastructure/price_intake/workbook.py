"""Reading spreadsheets (.xlsx, .xlsm, .xlsb, .xls, .ods) with python-calamine into sheets."""

import io
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Final

from python_calamine import CalamineWorkbook

from gorbusha.features.catalog.application.price_intake.contracts import WorkbookReadError
from gorbusha.features.catalog.domain.price_intake.sheets import CellValue, RawSheet, clean_text

MAX_SHEETS: Final = 64
MAX_ROWS: Final = 200_000
MAX_CELLS: Final = 2_000_000


def read_spreadsheet(data: bytes) -> tuple[RawSheet, ...]:
    """Every sheet of a workbook with its merged cells expanded; blocking, run in a thread."""
    try:
        workbook = CalamineWorkbook.from_filelike(io.BytesIO(data))
        names = workbook.sheet_names
        if len(names) > MAX_SHEETS:
            raise WorkbookReadError("too_large")
        sheets: list[RawSheet] = []
        cells = 0
        for name in names:
            sheet = workbook.get_sheet_by_name(name)
            height, width = sheet.total_height, sheet.total_width
            if height > MAX_ROWS or width > 200:
                raise WorkbookReadError("too_large")
            cells += height * width
            if cells > MAX_CELLS:
                raise WorkbookReadError("too_large")
            sheets.append(_sheet(workbook, name))
        return tuple(sheets)
    except WorkbookReadError:
        raise
    except Exception as error:  # у calamine своя иерархия ошибок, она не экспортируется
        raise WorkbookReadError("unreadable_file") from error


def _sheet(workbook: CalamineWorkbook, name: str) -> RawSheet:
    sheet = workbook.get_sheet_by_name(name)
    values = sheet.to_python()
    width = max((len(row) for row in values), default=0)
    rows = [_normalize_row(row, width) for row in values]
    _expand_merged(rows, list(sheet.merged_cell_ranges or ()))
    return RawSheet(name=clean_text(name), rows=tuple(tuple(row) for row in rows))


def _normalize_row(row: Sequence[object], width: int) -> list[CellValue]:
    normalized = [_normalize_cell(value) for value in row]
    return [*normalized, *([None] * (width - len(normalized)))]


def _normalize_cell(value: object) -> CellValue:
    if value is None or isinstance(value, (bool, int, float, Decimal, date, datetime)):
        return value
    if isinstance(value, str):
        return clean_text(value)
    return clean_text(str(value))


def _expand_merged(
    rows: list[list[CellValue]], ranges: list[tuple[tuple[int, int], tuple[int, int]]]
) -> None:
    """Fill every cell of a merged range with the value of its top-left cell."""
    for (top, left), (bottom, right) in ranges:
        if top >= len(rows):
            continue
        value = rows[top][left] if left < len(rows[top]) else None
        if value is None:
            continue
        for row_index in range(top, min(bottom, len(rows) - 1) + 1):
            row = rows[row_index]
            for column in range(left, min(right, len(row) - 1) + 1):
                row[column] = value
