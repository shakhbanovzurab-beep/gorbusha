"""Reading a filled catalogue workbook into selected product rows."""

import io
import zipfile
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from openpyxl.worksheet.worksheet import Worksheet

MAX_EXCEL_BYTES: Final = 10 * 1024 * 1024
MAX_UNCOMPRESSED: Final = 100 * 1024 * 1024
MAX_ARCHIVE_ENTRIES: Final = 1000
MAX_TEXT: Final = 1000
MAX_SELECTED: Final = 5000
MARKERS: Final = frozenset({"✓", "✔", "x", "х", "✕", "✖", "+", "1", "да", "yes", "true", "v", "√"})
ALIASES: Final = {
    "select": ("выбрать", "выбор", "отметка"),
    "quantity": ("количество", "кол-во", "колво"),
    "sku": ("артикул", "sku"),
    "name": ("название", "наименование", "товар"),
    "brand": ("бренд",),
    "price": ("цена",),
}


class ExcelFileError(Exception):
    """The uploaded file is not a workbook with the expected table."""


@dataclass(frozen=True, slots=True)
class ImportRow:
    """One marked row of a workbook before it is checked against the live catalogue."""

    sheet: str
    row: int
    sku: str
    name: str
    brand: str
    price: Decimal | None
    quantity: int | None
    problem: str | None = None


def parse_workbook(data: bytes) -> tuple[ImportRow, ...]:
    """Every marked row of every brand sheet; an unreadable file raises ExcelFileError."""
    if len(data) > MAX_EXCEL_BYTES:
        raise ExcelFileError("Файл больше 10 МБ.")
    _check_archive(data)
    from openpyxl import load_workbook  # noqa: PLC0415 — библиотека грузится с первым файлом

    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as error:  # недоверенный файл: любая ошибка чтения
        raise ExcelFileError("Не удалось открыть файл Excel.") from error
    try:
        found: list[ImportRow] = []
        sheets = 0
        for sheet in workbook.worksheets:
            rows = _selected_rows(sheet)
            if rows is None:
                continue
            sheets += 1
            found.extend(rows)
            if len(found) > MAX_SELECTED:
                raise ExcelFileError("Слишком много выбранных строк — не более 5000.")
        if sheets == 0:
            raise ExcelFileError("Не найдены листы с колонками «Выбрать» и «Количество».")
        return tuple(found)
    finally:
        workbook.close()


def _check_archive(data: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
            if (
                len(infos) > MAX_ARCHIVE_ENTRIES
                or sum(info.file_size for info in infos) > MAX_UNCOMPRESSED
            ):
                raise ExcelFileError("Файл слишком большой после распаковки.")
    except ExcelFileError:
        raise
    except (zipfile.BadZipFile, OSError) as error:
        raise ExcelFileError("Не удалось открыть файл Excel.") from error


def _selected_rows(sheet: Worksheet) -> list[ImportRow] | None:
    iterator = sheet.iter_rows(values_only=True)
    mapping: dict[str, int] | None = None
    header_row = 0
    for number, row in enumerate(iterator, start=1):
        if number > 10:
            break
        mapping = _header_map(row)
        if mapping is not None:
            header_row = number
            break
    if mapping is None:
        return None
    found: list[ImportRow] = []
    for number, row in enumerate(iterator, start=header_row + 1):
        if not any(cell not in (None, "") for cell in row):
            continue
        if not _marked(_cell(row, mapping["select"])):
            continue
        quantity = _quantity(_cell(row, mapping["quantity"]))
        found.append(
            ImportRow(
                sheet=str(sheet.title),
                row=number,
                sku=_text(_cell(row, mapping.get("sku"))),
                name=_text(_cell(row, mapping.get("name"))),
                brand=_text(_cell(row, mapping.get("brand"))),
                price=_price(_cell(row, mapping.get("price"))),
                quantity=quantity,
                problem=None if quantity is not None else "Укажите целое количество от 1 до 9999.",
            )
        )
    return found


def _header_map(row: tuple[object, ...]) -> dict[str, int] | None:
    found: dict[str, int] = {}
    for index, value in enumerate(row):
        header = _text(value).casefold()
        if not header:
            continue
        for field, aliases in ALIASES.items():
            if field in found:
                continue
            if any(
                header == alias or header.startswith((alias + " ", alias + ",", alias + "("))
                for alias in aliases
            ):
                found[field] = index
    if "select" in found and "quantity" in found and ("sku" in found or "name" in found):
        return found
    return None


def _cell(row: tuple[object, ...], index: int | None) -> object:
    if index is None or index >= len(row):
        return None
    return row[index]


def _marked(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int | float):
        return value == 1
    if value is None:
        return False
    return _text(value).casefold() in MARKERS


def _quantity(value: object) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        if isinstance(value, float) and not value.is_integer():
            return None
        count = int(value)
        return count if 1 <= count <= 9999 else None
    text = _text(value).replace(" ", "").replace("\u00a0", "").replace(",", ".")
    try:
        number = Decimal(text)
    except InvalidOperation:
        return None
    if not number.is_finite() or number != number.to_integral_value():
        return None
    count = int(number)
    return count if 1 <= count <= 9999 else None


def _price(value: object) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return Decimal(str(value))
    text = _text(value).replace(" ", "").replace("\u00a0", "").replace(",", ".")
    try:
        number = Decimal(text)
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def _text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()[:MAX_TEXT]
