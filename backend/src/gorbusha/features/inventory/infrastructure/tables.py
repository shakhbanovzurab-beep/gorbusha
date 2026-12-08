"""Reading an uploaded store price-list file into raw sheets (2026-12-08)."""

import csv
import io
from http import HTTPStatus
from typing import Final

from python_calamine import CalamineWorkbook

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.inventory.domain.imports import SourceSheet

CSV_TYPES: Final = frozenset({"text/csv", "application/csv"})
CSV_EXTENSIONS: Final = (".csv",)
EXCEL_EXTENSIONS: Final = (".xlsx", ".xls", ".xlsm")
SAMPLE: Final = 4096


class UnreadableTableError(AppError):
    """The file is not a workbook or a CSV this importer reads."""

    def __init__(self, code: str = "store_import_unreadable") -> None:
        super().__init__(code, HTTPStatus.UNPROCESSABLE_ENTITY)


def read_sheets(filename: str, content_type: str, data: bytes) -> tuple[SourceSheet, ...]:
    """The sheets of a workbook, or the one table of a CSV."""
    name = filename.casefold()
    if name.endswith(CSV_EXTENSIONS) or content_type.casefold() in CSV_TYPES:
        return (_csv_sheet(filename, data),)
    if name.endswith(EXCEL_EXTENSIONS) or "spreadsheet" in content_type.casefold():
        return _excel_sheets(data)
    raise UnreadableTableError("store_import_unsupported_file")


def _csv_sheet(filename: str, data: bytes) -> SourceSheet:
    text = _decode(data)
    try:
        dialect = csv.Sniffer().sniff(text[:SAMPLE], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = tuple(tuple(row) for row in csv.reader(io.StringIO(text), dialect))
    return SourceSheet(filename, rows)


def _excel_sheets(data: bytes) -> tuple[SourceSheet, ...]:
    try:
        workbook = CalamineWorkbook.from_filelike(io.BytesIO(data))
        sheets = []
        for name in workbook.sheet_names:
            values = workbook.get_sheet_by_name(name).to_python()
            sheets.append(SourceSheet(name, tuple(tuple(row) for row in values)))
        return tuple(sheets)
    except Exception as error:  # calamine raises its own error hierarchy
        raise UnreadableTableError() from error


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UnreadableTableError()
