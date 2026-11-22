"""Parsing a price list into canonical rows (G1.2).

The reader gives sheets of cells; this module finds the header row, maps Russian and
English column names onto the canonical fields, validates each row and reports the bad
ones by row and column. It never guesses a missing price or stock: a row that cannot be
read is skipped and named in the report.
"""

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Final

from gorbusha.features.catalog.domain.places import OfferPlace, PlaceCategory, PlaceKind
from gorbusha.features.catalog.domain.products import storage_of

MAX_ERRORS: Final = 200
HEADER_SCAN: Final = 25
CELL_SEPARATORS = re.compile(r"[\s\u00a0]+")
PRICE_NOISE = re.compile(r"[₽$€]|руб\.?|р\.?|rub", re.IGNORECASE)


class PriceListKind(StrEnum):
    """What a file is: current prices, a pre-order list or stock quantities."""

    PRICE = "price"
    PREORDER = "preorder"
    STOCK = "stock"


class PriceListStatus(StrEnum):
    """How far an import has got."""

    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class RawSheet:
    """One sheet of a workbook: its name and its rows of cells."""

    name: str
    rows: tuple[tuple[object, ...], ...]


@dataclass(frozen=True, slots=True)
class ParsedRow:
    """One readable row of a price list."""

    row: int
    name: str
    brand: str
    sku: str | None
    price: Decimal | None
    stock: int | None
    currency: str
    storage: str | None
    place: OfferPlace | None


@dataclass(frozen=True, slots=True)
class RowError:
    """A row skipped by the parser, with the reason and the field."""

    row: int
    code: str
    field: str | None = None


@dataclass(frozen=True, slots=True)
class ParseResult:
    """The rows read and the rows skipped; `fatal` names a file that has no header."""

    rows: tuple[ParsedRow, ...]
    errors: tuple[RowError, ...]
    fatal: str | None = None
    skipped: int = 0


FIELDS: Final = {
    "name": ("name", "наименование", "товар", "продукт", "модель", "model"),
    "brand": ("brand", "бренд", "производитель", "марка", "vendor"),
    "sku": ("sku", "артикул", "код", "code", "артикул поставщика"),
    "price": ("price", "цена", "стоимость", "закупка", "закупочная цена", "цена руб"),
    "stock": ("stock", "остаток", "остатки", "количество", "кол во", "наличие"),
    "currency": ("currency", "валюта"),
    "storage": ("storage", "память", "объем", "объём"),
    "country": ("country", "страна", "происхождение"),
    "category": ("category", "категория"),
    "emoji": ("emoji", "эмодзи", "значок"),
}
ALIASES: Final = {alias: field for field, aliases in FIELDS.items() for alias in aliases}
REQUIRED: Final = {
    PriceListKind.PRICE: ("name", "price"),
    PriceListKind.PREORDER: ("name", "price"),
    PriceListKind.STOCK: ("name", "stock"),
}


def parse_price_list(kind: PriceListKind, sheets: tuple[RawSheet, ...]) -> ParseResult:
    """Read the first sheet with a header and validate its rows."""
    if not sheets:
        return ParseResult((), (), fatal="empty_file")
    for sheet in sheets:
        found = _header(sheet.rows, kind)
        if found is None:
            continue
        index, columns = found
        rows: list[ParsedRow] = []
        errors: list[RowError] = []
        skipped = 0
        for number, cells in enumerate(sheet.rows[index + 1 :], start=index + 2):
            if not any(_text(cell) for cell in cells):
                continue
            parsed, error = _row(number, cells, columns, kind)
            if parsed is not None:
                rows.append(parsed)
            elif error is not None:
                skipped += 1
                if len(errors) < MAX_ERRORS:
                    errors.append(error)
        return ParseResult(tuple(rows), tuple(errors), skipped=skipped)
    return ParseResult((), (), fatal="no_header")


def _header(
    rows: tuple[tuple[object, ...], ...], kind: PriceListKind
) -> tuple[int, dict[str, int]] | None:
    required = REQUIRED[kind]
    for index, cells in enumerate(rows[:HEADER_SCAN]):
        columns: dict[str, int] = {}
        for position, cell in enumerate(cells):
            field = ALIASES.get(_header_key(cell))
            if field is not None and field not in columns:
                columns[field] = position
        if all(field in columns for field in required):
            return index, columns
    return None


def _row(
    number: int,
    cells: tuple[object, ...],
    columns: dict[str, int],
    kind: PriceListKind,
) -> tuple[ParsedRow | None, RowError | None]:
    name = _text(_cell(cells, columns, "name"))
    if not name:
        return None, RowError(number, "name_missing", "name")
    brand = _text(_cell(cells, columns, "brand"))
    sku = _text(_cell(cells, columns, "sku")) or None
    currency = (_text(_cell(cells, columns, "currency")) or "RUB").upper()
    if len(currency) != 3 or not currency.isalpha():
        currency = "RUB"
    price = _price(_cell(cells, columns, "price"))
    stock = _stock(_cell(cells, columns, "stock"))
    if kind is PriceListKind.PREORDER:
        stock = 0
    if kind is not PriceListKind.STOCK and (price is None or price <= 0):
        return None, RowError(number, "price_missing", "price")
    if kind is PriceListKind.STOCK and stock is None:
        return None, RowError(number, "stock_missing", "stock")
    place, place_error = _place(cells, columns)
    if place_error is not None:
        return None, RowError(number, place_error, "country")
    storage = _text(_cell(cells, columns, "storage")) or storage_of(name)
    return (
        ParsedRow(
            row=number,
            name=name,
            brand=brand,
            sku=sku,
            price=price,
            stock=stock,
            currency=currency,
            storage=storage,
            place=place,
        ),
        None,
    )


def _place(
    cells: tuple[object, ...], columns: dict[str, int]
) -> tuple[OfferPlace | None, str | None]:
    country = _text(_cell(cells, columns, "country")).upper()
    if country:
        if len(country) == 2 and country.isalpha():
            return OfferPlace(PlaceKind.COUNTRY, code=country), None
        return None, "country_invalid"
    category = _text(_cell(cells, columns, "category")).casefold()
    if category:
        try:
            chip = PlaceCategory(category)
        except ValueError:
            return None, "category_invalid"
        emoji = _text(_cell(cells, columns, "emoji"))
        return OfferPlace(PlaceKind.CATEGORY, category=chip, emoji=emoji), None
    return None, None


def _cell(cells: tuple[object, ...], columns: dict[str, int], field: str) -> object | None:
    position = columns.get(field)
    if position is None or position >= len(cells):
        return None
    return cells[position]


def _header_key(value: object) -> str:
    text = _text(value).casefold().replace("ё", "е")
    text = re.sub(r"[,.;:()\[\]/]", " ", text)
    return CELL_SEPARATORS.sub(" ", text).strip()


def _text(value: object | None) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _price(value: object | None) -> Decimal | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float, Decimal)):
        return Decimal(str(value))
    text = PRICE_NOISE.sub("", _text(value)).replace(",", ".").replace(" ", "")
    if not text:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _stock(value: object | None) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float, Decimal)):
        return int(value)
    text = _text(value).casefold()
    if text in {"нет", "под заказ", "-", "—"}:
        return 0
    digits = re.search(r"\d+", text)
    return int(digits.group()) if digits is not None else None
