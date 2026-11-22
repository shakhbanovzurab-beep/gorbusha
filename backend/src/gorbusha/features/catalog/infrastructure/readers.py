"""Reading a price-list file into sheets of cells (G1.2).

XLSX/XLS go through `python-calamine`; CSV through the standard reader with a delimiter
sniff and UTF-8/CP1251 decoding. Format is chosen by the filename and content type, and
a file that cannot be read is a coded refusal, never a partial import.
"""

import csv
import io
from http import HTTPStatus
from typing import Final

from python_calamine import CalamineWorkbook

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.catalog.domain.imports import RawSheet

CSV_TYPES: Final = frozenset({"text/csv", "application/csv"})
CSV_EXTENSIONS: Final = (".csv",)
EXCEL_EXTENSIONS: Final = (".xlsx", ".xls", ".xlsm")
SAMPLE = 4096


class UnreadablePriceListError(AppError):
    """The file is not a workbook or a CSV this parser reads."""

    def __init__(self, code: str = "unreadable_file") -> None:
        super().__init__(code, HTTPStatus.UNPROCESSABLE_ENTITY)


def read_sheets(filename: str, content_type: str, data: bytes) -> tuple[RawSheet, ...]:
    """The sheets of a workbook, or the one table of a CSV."""
    name = filename.casefold()
    if name.endswith(CSV_EXTENSIONS) or content_type.casefold() in CSV_TYPES:
        return (_csv_sheet(filename, data),)
    if name.endswith(EXCEL_EXTENSIONS) or "spreadsheet" in content_type.casefold():
        return _excel_sheets(data)
    raise UnreadablePriceListError("unsupported_file")


def _csv_sheet(filename: str, data: bytes) -> RawSheet:
    text = _decode(data)
    sample = text[:SAMPLE]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    rows = tuple(tuple(row) for row in csv.reader(io.StringIO(text), dialect))
    return RawSheet(filename, rows)


def _excel_sheets(data: bytes) -> tuple[RawSheet, ...]:
    try:
        workbook = CalamineWorkbook.from_filelike(io.BytesIO(data))
        sheets = []
        for name in workbook.sheet_names:
            values = workbook.get_sheet_by_name(name).to_python()
            sheets.append(RawSheet(name, tuple(tuple(row) for row in values)))
        return tuple(sheets)
    except Exception as error:  # calamine's errors are its own hierarchy
        raise UnreadablePriceListError("unreadable_file") from error


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise UnreadablePriceListError("unreadable_file")
