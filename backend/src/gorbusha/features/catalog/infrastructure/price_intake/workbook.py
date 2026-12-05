"""Reading .xls/.xlsx workbooks with python-calamine into normalized sheets."""

import io
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Final

from python_calamine import CalamineWorkbook

from gorbusha.features.catalog.domain.price_intake.sheets import (
    CellValue,
    RawSheet,
    WorkbookData,
    clean_text,
)

EXCEL_EXTENSIONS: Final = frozenset({".xls", ".xlsx", ".xlsm"})


class WorkbookReadError(RuntimeError):
    """The file is not a readable Excel workbook."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class CalamineWorkbookReader:
    """The single ingestion adapter: file bytes in, normalized sheets out."""

    def read(self, path: Path) -> WorkbookData:
        """Read a workbook from disk and expand its merged cells."""
        if path.suffix.casefold() not in EXCEL_EXTENSIONS:
            raise WorkbookReadError("unsupported_file")
        try:
            data = path.read_bytes()
        except OSError as error:
            raise WorkbookReadError("file_unreadable") from error
        return self.read_bytes(path.name, data)

    def read_bytes(self, filename: str, data: bytes) -> WorkbookData:
        """Read workbook bytes; the filename is kept as context for every row."""
        if Path(filename).suffix.casefold() not in EXCEL_EXTENSIONS:
            raise WorkbookReadError("unsupported_file")
        try:
            workbook = CalamineWorkbook.from_filelike(io.BytesIO(data))
        except Exception as error:  # calamine has its own error hierarchy
            raise WorkbookReadError("unreadable_file") from error
        sheets = tuple(_sheet(workbook, name) for name in workbook.sheet_names)
        return WorkbookData(filename=filename, sheets=sheets)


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
