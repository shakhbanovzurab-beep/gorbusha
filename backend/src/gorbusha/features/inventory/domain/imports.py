"""Reading a store's price-list table into manual products (2026-12-08)."""

import hashlib
import re
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Final

MAX_ROWS: Final = 5000
MAX_PROBLEMS: Final = 200
HEADER_SCAN: Final = 25
PRICE_NOISE = re.compile(r"[₽$€]|руб\.?|р\.?|rub", re.IGNORECASE)
NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
SPACES = re.compile(r"[\s\u00a0]+")
FLAG = re.compile(r"[\U0001F1E6-\U0001F1FF]{2}")
BLOCK_DATE = re.compile(r"^\s*\d{1,2}\s+[^\W\d_]{3,}", re.IGNORECASE)
TRAILING_PRICE = re.compile(r"(?P<price>\d[\d\s\u00a0.,]*)\s*$")
GENERIC_SHEETS = frozenset({"", "sheet", "sheet1", "лист", "лист1", "прайс", "price"})
TRUE_WORDS = frozenset({"да", "есть", "вналичии", "yes", "true", "+"})
FALSE_WORDS = frozenset({"нет", "no", "false", "-", "0"})
MEMORY_TOKEN = re.compile(r"(?<!\d)(\d{1,4})\s*(gb|гб|tb|тб)\b", re.IGNORECASE)
COUNTRIES = {
    "AE": "ОАЭ", "AU": "Австралия", "CA": "Канада", "CN": "Китай", "DE": "Германия",
    "EG": "Египет", "ES": "Испания", "EU": "Европа", "FR": "Франция", "GB": "Великобритания",
    "HK": "Гонконг", "IL": "Израиль", "IN": "Индия", "IT": "Италия", "JP": "Япония",
    "KR": "Корея", "KZ": "Казахстан", "MY": "Малайзия", "PL": "Польша", "RU": "Россия",
    "SA": "Саудовская Аравия", "SG": "Сингапур", "TH": "Таиланд", "TR": "Турция",
    "US": "США", "VN": "Вьетнам", "ZA": "ЮАР",
}  # fmt: skip

# Заголовки сравниваются без пробелов, знаков и регистра: «Цена, ₽» и «цена ₽» — одно и то же.
NAME = frozenset(
    {
        "наименование",
        "название",
        "товар",
        "продукт",
        "модель",
        "наиментовара",
        "наименованиетовара",
        "назваетовара",
        "наименованиепродукта",
        "name",
        "product",
        "productname",
        "itemname",
        "title",
    }
)
SKU = frozenset({"артикул", "артикулпоставщика", "sku", "код", "code", "vendorcode", "productcode"})
PURCHASE = frozenset(
    {
        "закупка",
        "закупочнаяцена",
        "ценазакупки",
        "purchaseprice",
        "purchase",
        "cost",
        "себестоимость",
    }
)
RETAIL = frozenset(
    {"ценапродажи", "розничнаяцена", "ценареализации", "retailprice", "retail", "saleprice"}
)
PRICE = frozenset({"цена", "ценазашт", "ценазаштуку", "price", "стоимость", "costprice"})
STOCK = frozenset(
    {
        "остаток",
        "остатки",
        "количество",
        "колво",
        "наличие",
        "колвонаскладе",
        "остатокнаскладе",
        "stock",
        "quantity",
        "qty",
        "available",
    }
)
SUPPLIER = frozenset({"поставщик", "supplier", "vendor", "поставщиктовара", "suppliername"})
CATEGORY = frozenset({"категория", "category", "группа", "раздел", "group", "categoryname"})
MEMORY = frozenset({"память", "объем", "объём", "storage", "memory", "rom"})
COLOR = frozenset({"цвет", "color", "colour"})
COUNTRY = frozenset({"страна", "происхождение", "country", "origin"})


@dataclass(frozen=True, slots=True)
class SourceSheet:
    """One sheet of the file as raw cells."""

    name: str
    rows: tuple[tuple[object, ...], ...]


@dataclass(frozen=True, slots=True)
class ImportRow:
    """One readable product row; a missing price or stock stays None."""

    sheet: str
    row: int
    name: str
    sku: str
    supplier: str
    category: str
    purchase_price: Decimal | None
    retail_price: Decimal | None
    stock: int | None
    generated_sku: bool = False
    memory: str = ""
    color: str = ""
    country: str = ""


@dataclass(frozen=True, slots=True)
class RowProblem:
    """A skipped row with the reason the store can act on."""

    sheet: str
    row: int
    code: str


@dataclass(frozen=True, slots=True)
class ParseOutcome:
    """Readable rows, skipped rows and a fatal file-level refusal."""

    rows: tuple[ImportRow, ...]
    problems: tuple[RowProblem, ...]
    skipped: int = 0
    fatal: str | None = None


def parse_product_sheets(sheets: tuple[SourceSheet, ...]) -> ParseOutcome:
    """Read header sheets and brand-block sheets; rows that cannot be imported are named."""
    rows: list[ImportRow] = []
    problems: list[RowProblem] = []
    skipped = 0
    found = False
    for sheet in sheets:
        header = _header(sheet.rows)
        if header is None:
            continue
        found = True
        index, columns = header
        skipped += _header_rows(sheet, index, columns, rows, problems)
    for sheet in sheets:
        if _header(sheet.rows) is not None:
            continue
        block = _block_rows(sheet, MAX_ROWS - len(rows))
        if block is not None:
            found = True
            rows.extend(block)
    if not found:
        return ParseOutcome((), tuple(problems), skipped, "no_header")
    return ParseOutcome(tuple(rows), tuple(problems), skipped)


def _header_rows(
    sheet: SourceSheet,
    index: int,
    columns: dict[str, int],
    rows: list[ImportRow],
    problems: list[RowProblem],
) -> int:
    skipped = 0
    for number, cells in enumerate(sheet.rows[index + 1 :], start=index + 2):
        if _empty(cells):
            continue
        if len(rows) >= MAX_ROWS:
            skipped += 1
            if len(problems) < MAX_PROBLEMS:
                problems.append(RowProblem(sheet.name, number, "too_many_rows"))
            continue
        parsed = _row(sheet.name, number, cells, columns)
        if isinstance(parsed, str):
            skipped += 1
            if len(problems) < MAX_PROBLEMS:
                problems.append(RowProblem(sheet.name, number, parsed))
            continue
        rows.append(parsed)
    return skipped


def normalize_sku(sku: str) -> str:
    """The key a price-list row and a stored product are matched by."""
    return sku.strip().casefold()


def parse_money(value: object) -> Decimal | None:
    """A positive price from text or a number, or a refusal marker."""
    text = _text(value)
    if not text:
        return None
    cleaned = PRICE_NOISE.sub("", text)
    cleaned = SPACES.sub("", cleaned).replace(",", ".")
    match = NUMBER.search(cleaned)
    if match is None:
        raise ValueError(text)
    try:
        amount = Decimal(match.group(0))
    except InvalidOperation as error:
        raise ValueError(text) from error
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def parse_stock(value: object) -> int:
    """A whole non-negative quantity; "in stock" is one and "out of stock" is zero."""
    text = _text(value)
    if not text:
        return 0
    key = SPACES.sub("", text.casefold())
    if key in TRUE_WORDS:
        return 1
    if key in FALSE_WORDS:
        return 0
    match = NUMBER.search(text)
    if match is None:
        return 0
    try:
        return max(0, int(Decimal(match.group(0).replace(",", "."))))
    except InvalidOperation, ValueError:
        return 0


def _row(
    sheet: str, number: int, cells: tuple[object, ...], columns: dict[str, int]
) -> ImportRow | str:
    name = _text(_cell(cells, columns, "name"))[:301]
    sku = _text(_cell(cells, columns, "sku"))[:121]
    if not sku:
        digest = hashlib.sha256(name.casefold().encode()).hexdigest()
        sku = f"AUTO-{digest[:12].upper()}"
    problem = _row_problem(name, sku)
    if problem is not None:
        return problem
    memory = _text(_cell(cells, columns, "memory"))[:40] or memory_of(name)
    color = _text(_cell(cells, columns, "color"))[:80] or color_of(name)
    country = _text(_cell(cells, columns, "country"))[:80]
    try:
        purchase = _money(_cell(cells, columns, "purchase"))
        retail = _money(_cell(cells, columns, "retail"))
        generic = _money(_cell(cells, columns, "price"))
    except ValueError:
        return "price_invalid"
    if purchase is None and generic is not None:
        purchase = generic
    if purchase is None and retail is None:
        stock = _stock(cells, columns)
        if stock is None:
            return "price_or_stock_required"
        return ImportRow(
            sheet,
            number,
            name,
            sku,
            _text(_cell(cells, columns, "supplier"))[:120],
            _text(_cell(cells, columns, "category"))[:120],
            None,
            None,
            stock,
            generated_sku=not bool(_text(_cell(cells, columns, "sku"))),
            memory=memory,
            color=color,
            country=country,
        )
    stock = _stock(cells, columns)
    return ImportRow(
        sheet,
        number,
        name,
        sku,
        _text(_cell(cells, columns, "supplier"))[:120],
        _text(_cell(cells, columns, "category"))[:120],
        purchase,
        retail,
        stock,
        generated_sku=not bool(_text(_cell(cells, columns, "sku"))),
        memory=memory,
        color=color,
        country=country,
    )


def _row_problem(name: str, sku: str) -> str | None:
    if not name:
        return "name_required"
    if len(name) > 300:
        return "name_too_long"
    if len(sku) > 120:
        return "sku_too_long"
    return None


def _block_rows(sheet: SourceSheet, remaining: int) -> tuple[ImportRow, ...] | None:
    """A brand sheet: a product line, then its «18 Nov 🇮🇳 52050» offers."""
    if remaining <= 0:
        return None
    current: str | None = None
    products: dict[str, tuple[str, Decimal | None, str]] = {}
    for row in sheet.rows:
        text = " ".join(_text(cell) for cell in row if _text(cell)).strip()
        if not text:
            continue
        price = _offer_price(text)
        if price is not None:
            if current is None:
                continue
            key = current.casefold()
            known = products.get(key)
            if known is None or (known[1] is None or price < known[1]):
                products[key] = (current, price, _flag_country(text))
            continue
        current = text
    if not products:
        return None
    category = "" if sheet.name.casefold() in GENERIC_SHEETS else sheet.name[:120]
    return tuple(
        ImportRow(
            sheet.name,
            index + 1,
            name,
            f"AUTO-{hashlib.sha256(name.casefold().encode()).hexdigest()[:12].upper()}",
            "",
            category,
            price,
            None,
            None,
            generated_sku=True,
            memory=memory_of(name),
            color=color_of(name),
            country=country,
        )
        for index, (name, price, country) in enumerate(products.values())
        if len(name) <= 300
    )[:remaining]


def _flag_country(text: str) -> str:
    found = FLAG.search(text)
    if found is None:
        return ""
    code = "".join(chr(ord(letter) - 0x1F1E6 + 65) for letter in found.group(0))
    return COUNTRIES.get(code, code)


def memory_of(name: str) -> str:
    """The storage size written in the product's name, normalised to "128 GB"."""
    matches = list(MEMORY_TOKEN.finditer(name))
    if not matches:
        return ""
    last = matches[-1]
    unit = "ТБ" if last.group(2).casefold() in {"tb", "тб"} else "ГБ"
    return f"{int(last.group(1))} {unit}"


def color_of(name: str) -> str:
    """The colour written after the storage size and before any parentheses."""
    matches = list(MEMORY_TOKEN.finditer(name))
    if not matches:
        return ""
    tail = name[matches[-1].end() :].strip(" -,")
    return tail.split("(", 1)[0].strip()[:80]


def _offer_price(text: str) -> Decimal | None:
    if FLAG.search(text) is None and BLOCK_DATE.search(text) is None:
        return None
    match = TRAILING_PRICE.search(text)
    if match is None:
        return None
    try:
        amount = parse_money(match.group("price"))
    except ValueError:
        return None
    return amount if amount is not None and amount > 0 else None


def _header(rows: tuple[tuple[object, ...], ...]) -> tuple[int, dict[str, int]] | None:
    for index, row in enumerate(rows[:HEADER_SCAN]):
        columns: dict[str, int] = {}
        for position, value in enumerate(row):
            key = _key(value)
            field = _field(key)
            if field is not None and field not in columns:
                columns[field] = position
        has_price = any(name in columns for name in ("purchase", "retail", "price"))
        if "name" in columns and (has_price or "stock" in columns):
            return index, columns
    return None


def _field(key: str) -> str | None:
    fields = (
        ("name", NAME),
        ("sku", SKU),
        ("purchase", PURCHASE),
        ("retail", RETAIL),
        ("stock", STOCK),
        ("supplier", SUPPLIER),
        ("category", CATEGORY),
        ("memory", MEMORY),
        ("color", COLOR),
        ("country", COUNTRY),
        ("price", PRICE),
    )
    for field, aliases in fields:
        if key in aliases:
            return field
    return None


def _cell(cells: tuple[object, ...], columns: dict[str, int], field: str) -> object:
    index = columns.get(field)
    return None if index is None or index >= len(cells) else cells[index]


def _money(value: object) -> Decimal | None:
    amount = parse_money(value)
    if amount is not None and amount < 0:
        raise ValueError("negative")
    return amount


def _stock(cells: tuple[object, ...], columns: dict[str, int]) -> int | None:
    if "stock" not in columns:
        return None
    return parse_stock(_cell(cells, columns, "stock"))


def _empty(cells: tuple[object, ...]) -> bool:
    return all(not _text(cell) for cell in cells)


def _text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _key(value: object) -> str:
    text = _text(value).casefold().replace("ё", "е")
    text = re.sub(r"(руб[\w]*|rub[\w]*|₽)", "", text)
    return re.sub(r"[^0-9a-zа-я]+", "", text)
