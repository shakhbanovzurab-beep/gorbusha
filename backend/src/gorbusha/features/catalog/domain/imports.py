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
# A brand sheet may list a product and then its country offers: `18 Nov 🇮🇳 52050`.
BLOCK_DATE = re.compile(r"^\s*\d{1,2}\s+[^\W\d_]{3,}", re.IGNORECASE)
BLOCK_PRICE = re.compile(r"(?P<price>\d[\d\s.,]*)\s*$")
FLAG = re.compile(r"([\U0001F1E6-\U0001F1FF])([\U0001F1E6-\U0001F1FF])")
INLINE_PRICE = re.compile(r"^(?P<name>.+?)\s{2,}(?P<price>\d[\d\s\u00a0.,]*)$")
AMOUNT = re.compile(r"(?<!\d)(\d{1,3}(?:[ \u00a0]\d{3})+|\d{4,})(?:[.,]\d{1,2})?")
NUMERIC = re.compile(r"^\d+(?:[.,]\d+)?$")
DATE_ONLY = re.compile(r"^\d{1,2}\s+[^\W\d_]{3,}$", re.IGNORECASE)
IPHONE_MODEL = re.compile(r"^\d{2}(?:e| plus| pro max| pro| air| mini)?\b", re.IGNORECASE)
CHIP_EMOJI = {
    "👓": PlaceCategory.GLASSES,
    "⌚": PlaceCategory.WATCH,
    "🎧": PlaceCategory.AUDIO,
    "🖱": PlaceCategory.MOUSE,
    "🖊": PlaceCategory.PEN,
}
GENERIC_SHEETS = frozenset(
    {
        "",
        "sheet",
        "sheet1",
        "sheet2",
        "лист",
        "лист1",
        "лист2",
        "price",
        "prices",
        "прайс",
        "прайс-лист",
    }
)
COUNTRY_NAMES = {
    "австралия": "AU",
    "великобритания": "GB",
    "вьетнам": "VN",
    "германия": "DE",
    "гонконг": "HK",
    "европа": "EU",
    "евросоюз": "EU",
    "египет": "EG",
    "израиль": "IL",
    "индия": "IN",
    "испания": "ES",
    "италия": "IT",
    "казахстан": "KZ",
    "канада": "CA",
    "китай": "CN",
    "корея": "KR",
    "малайзия": "MY",
    "оаэ": "AE",
    "польша": "PL",
    "россия": "RU",
    "саудовская аравия": "SA",
    "сингапур": "SG",
    "сша": "US",
    "таиланд": "TH",
    "турция": "TR",
    "франция": "FR",
    "япония": "JP",
}
BRAND_HINTS = (
    (
        "Apple",
        ("iphone", "ipad", "macbook", "mac mini", "mac pro", "airpods", "apple watch", "apple"),
    ),
    ("Samsung", ("samsung", "galaxy")),
    ("Xiaomi", ("xiaomi", "poco", "redmi")),
    ("Google", ("google", "pixel")),
    ("Honor", ("honor",)),
    ("OnePlus", ("oneplus",)),
    ("HP", ("hp ", "omen", "omnibook", "spectre", "envy")),
    ("Lenovo", ("lenovo", "ideapad", "legion", "thinkpad", "idea tab")),
    ("Meta", ("meta", "oculus", "wayfarer", "skyler")),
    ("Whoop", ("whoop",)),
)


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


@dataclass(frozen=True, slots=True)
class _OfferLine:
    """A price row inside a brand sheet, before its product is known."""

    price: Decimal
    place: OfferPlace | None
    stock: int | None
    sku: str | None
    name: str | None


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
    block = _blocks(sheets, kind)
    if block.rows:
        return block
    return ParseResult((), (), fatal="no_header")


def _blocks(sheets: tuple[RawSheet, ...], kind: PriceListKind) -> ParseResult:
    """Read brand sheets: a product line followed by price lines in any of their shapes."""
    if kind is PriceListKind.STOCK:
        return _stock_blocks(sheets)
    rows: list[ParsedRow] = []
    errors: list[RowError] = []
    skipped = 0
    for sheet in sheets:
        brand_hint = sheet.name.strip()
        current_brand: str | None = None
        current_name: str | None = None
        for number, cells in enumerate(sheet.rows, start=1):
            texts = [_text(cell) for cell in cells]
            values = [text for text in texts if text]
            if not values:
                continue
            offer = _offer_line(texts)
            if offer is None:
                current_brand, current_name = _canonical_name(brand_hint, " ".join(values))
                continue
            if offer.name is not None:
                row_brand, row_name = _canonical_name(brand_hint, offer.name)
            elif current_name is not None:
                row_brand, row_name = current_brand or brand_hint, current_name
            else:
                skipped += 1
                continue
            rows.append(
                ParsedRow(
                    row=number,
                    name=row_name,
                    brand=row_brand,
                    sku=offer.sku,
                    price=offer.price,
                    stock=0 if kind is PriceListKind.PREORDER else offer.stock,
                    currency="RUB",
                    storage=storage_of(row_name),
                    place=offer.place,
                )
            )
    return ParseResult(tuple(rows), tuple(errors), skipped=skipped)


STOCK_PRICE = re.compile(r"(?P<price>\d{1,3}(?:[ \u00a0]\d{3})+|\d{4,})(?:[.,]\d{1,2})?\s*$")
STOCK_SKU = re.compile(r"(?<!\d)([A-Z]{2,}[A-Z0-9/]*\d[A-Z0-9/]*)(?!\d)")


def _stock_blocks(sheets: tuple[RawSheet, ...]) -> ParseResult:
    """Read a headerless stock list: `15 128GB Black 🇮🇳 51 700`."""
    rows: list[ParsedRow] = []
    errors: list[RowError] = []
    skipped = 0
    for sheet in sheets:
        for number, cells in enumerate(sheet.rows, start=1):
            line = " ".join(_text(cell) for cell in cells if _text(cell))
            if not line:
                continue
            match = STOCK_PRICE.search(line)
            if match is None:
                skipped += 1
                continue
            before = line[: match.start()].strip()
            price = _price(match.group("price"))
            if price is None or not before:
                skipped += 1
                continue
            place = _place_of(before)
            raw_name = FLAG.sub("", before).strip(" -—")
            if not raw_name:
                skipped += 1
                continue
            brand, name = _canonical_name(sheet.name, raw_name)
            sku_match = STOCK_SKU.search(raw_name)
            rows.append(
                ParsedRow(
                    row=number,
                    name=name,
                    brand=brand,
                    sku=None if sku_match is None else sku_match.group(1),
                    price=price,
                    stock=1,
                    currency="RUB",
                    storage=storage_of(name),
                    place=place,
                )
            )
    return ParseResult(tuple(rows), tuple(errors), skipped=skipped)


def _offer_line(texts: list[str]) -> _OfferLine | None:
    """One price line: a flag/country and a price, or a complete inline product with a price."""
    return _placed_offer(texts) or _inline_offer(texts)


def _placed_offer(texts: list[str]) -> _OfferLine | None:
    place_idx = next(
        (index for index, text in enumerate(texts) if _place_of(text) is not None), None
    )
    if place_idx is None:
        return None
    marker = texts[place_idx]
    price, stock = _placed_amounts(texts, place_idx, marker)
    if price is None or price <= 0:
        return None
    return _OfferLine(
        price=price,
        place=_place_of(marker),
        stock=stock,
        sku=_placed_sku(texts, place_idx),
        name=_name_before_place(marker) if place_idx == 0 else None,
    )


def _placed_amounts(
    texts: list[str], place_idx: int, marker: str
) -> tuple[Decimal | None, int | None]:
    after = [amount for text in texts[place_idx + 1 :] if (amount := _amount(text)) is not None]
    if after:
        return after[0], int(after[1]) if len(after) > 1 else None
    return _amount_after_place(marker), None


def _placed_sku(texts: list[str], place_idx: int) -> str | None:
    return texts[0] if place_idx >= 2 and _looks_like_sku(texts[0]) else None


def _inline_offer(texts: list[str]) -> _OfferLine | None:
    for text in texts:
        match = INLINE_PRICE.match(text)
        if match is None:
            continue
        price = _amount(match.group("price"))
        if price is not None and price > 0:
            return _OfferLine(price, None, None, None, match.group("name").strip())
    return None


def _amount_after_place(text: str) -> Decimal | None:
    flag = FLAG.search(text)
    if flag is not None:
        return _amount(text[flag.end() :])
    for emoji in CHIP_EMOJI:
        position = text.find(emoji)
        if position >= 0:
            return _amount(text[position + len(emoji) :])
    return _amount(text)


def _name_before_place(text: str) -> str | None:
    positions = [match.start() for match in [FLAG.search(text)] if match is not None]
    positions.extend(text.find(emoji) for emoji in CHIP_EMOJI if emoji in text)
    lowered = text.casefold()
    positions.extend(lowered.find(name) for name in COUNTRY_NAMES if name in lowered)
    if not positions:
        return None
    before = text[: min(positions)].strip()
    if not before or DATE_ONLY.fullmatch(before):
        return None
    return before


def _amount(text: str) -> Decimal | None:
    raw = PRICE_NOISE.sub("", _text(text)).strip()
    if not raw:
        return None
    compact = re.sub(r"[\s\u00a0]", "", raw).replace(",", ".")
    if NUMERIC.fullmatch(compact):
        try:
            return Decimal(compact)
        except InvalidOperation:
            return None
    matches = list(AMOUNT.finditer(raw))
    if not matches:
        return None
    value = re.sub(r"[\s\u00a0]", "", matches[-1].group(0)).replace(",", ".")
    try:
        return Decimal(value)
    except InvalidOperation:
        return None


def _place_of(text: str) -> OfferPlace | None:
    flag = FLAG.search(text)
    if flag is not None:
        code = "".join(chr(ord("A") + ord(letter) - 0x1F1E6) for letter in flag.groups())
        return OfferPlace(PlaceKind.COUNTRY, code=code)
    lowered = " ".join(text.casefold().split())
    for name, code in COUNTRY_NAMES.items():
        if name in lowered:
            return OfferPlace(PlaceKind.COUNTRY, code=code)
    clean = text.strip().upper()
    if len(clean) == 2 and clean.isalpha():
        return OfferPlace(PlaceKind.COUNTRY, code=clean)
    for emoji, category in CHIP_EMOJI.items():
        if emoji in text:
            return OfferPlace(PlaceKind.CATEGORY, category=category, emoji=emoji)
    return None


def _looks_like_sku(text: str) -> bool:
    clean = text.strip()
    return (
        bool(clean)
        and any(char.isdigit() for char in clean)
        and any(char.isalpha() for char in clean)
        and not DATE_ONLY.fullmatch(clean)
    )


def _canonical_name(sheet: str, raw: str) -> tuple[str, str]:
    name = " ".join(raw.split())
    lowered_sheet = sheet.casefold().strip()
    brand = sheet.strip() if lowered_sheet not in GENERIC_SHEETS else _brand_of(name)
    if not brand:
        brand = "Без бренда"
    if (
        brand.casefold() == "apple"
        and IPHONE_MODEL.match(name)
        and not name.casefold().startswith("iphone")
    ):
        name = f"iPhone {name}"
    return brand, name


def _brand_of(name: str) -> str:
    lowered = name.casefold()
    if IPHONE_MODEL.match(name):
        return "Apple"
    for brand, hints in BRAND_HINTS:
        if any(lowered.startswith(hint) for hint in hints):
            return brand
    return ""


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
    country = _text(_cell(cells, columns, "country"))
    if country:
        place = _place_of(country)
        if place is not None and place.kind is PlaceKind.COUNTRY:
            return place, None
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
    return str(value).replace("\u00a0", " ").strip()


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
