"""Reading a store's price-list table into manual products (2026-12-08).

Header sheets are read column by column (`import_columns`); brand sheets list a product line
followed by its offers. Prices, stock and the details in a name are read by `import_values`.
"""

import hashlib
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Final

from gorbusha.features.inventory.domain.import_columns import (
    cell,
    cell_text,
    find_header,
    is_empty,
)
from gorbusha.features.inventory.domain.import_values import (
    FLAG,
    color_of,
    flag_country,
    memory_of,
    parse_money,
    parse_stock,
)

MAX_ROWS: Final = 5000
MAX_PROBLEMS: Final = 200
BLOCK_DATE = re.compile(r"^\s*\d{1,2}\s+[^\W\d_]{3,}", re.IGNORECASE)
TRAILING_PRICE = re.compile(r"(?P<price>\d[\d\s\u00a0.,]*)\s*$")
GENERIC_SHEETS = frozenset({"", "sheet", "sheet1", "лист", "лист1", "прайс", "price"})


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
        header = find_header(sheet.rows)
        if header is None:
            continue
        found = True
        index, columns = header
        skipped += _header_rows(sheet, index, columns, rows, problems)
    for sheet in sheets:
        if find_header(sheet.rows) is not None:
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
        if is_empty(cells):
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


def _row(
    sheet: str, number: int, cells: tuple[object, ...], columns: dict[str, int]
) -> ImportRow | str:
    name = cell_text(cell(cells, columns, "name"))[:301]
    sku = cell_text(cell(cells, columns, "sku"))[:121]
    if not sku:
        digest = hashlib.sha256(name.casefold().encode()).hexdigest()
        sku = f"AUTO-{digest[:12].upper()}"
    problem = _row_problem(name, sku)
    if problem is not None:
        return problem
    memory = cell_text(cell(cells, columns, "memory"))[:40] or memory_of(name)
    color = cell_text(cell(cells, columns, "color"))[:80] or color_of(name)
    country = cell_text(cell(cells, columns, "country"))[:80]
    try:
        purchase = _money(cell(cells, columns, "purchase"))
        retail = _money(cell(cells, columns, "retail"))
        generic = _money(cell(cells, columns, "price"))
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
            cell_text(cell(cells, columns, "supplier"))[:120],
            cell_text(cell(cells, columns, "category"))[:120],
            None,
            None,
            stock,
            generated_sku=not bool(cell_text(cell(cells, columns, "sku"))),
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
        cell_text(cell(cells, columns, "supplier"))[:120],
        cell_text(cell(cells, columns, "category"))[:120],
        purchase,
        retail,
        stock,
        generated_sku=not bool(cell_text(cell(cells, columns, "sku"))),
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
        text = " ".join(cell_text(cell) for cell in row if cell_text(cell)).strip()
        if not text:
            continue
        price = _offer_price(text)
        if price is not None:
            if current is None:
                continue
            key = current.casefold()
            known = products.get(key)
            if known is None or (known[1] is None or price < known[1]):
                products[key] = (current, price, flag_country(text))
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


def _money(value: object) -> Decimal | None:
    amount = parse_money(value)
    if amount is not None and amount < 0:
        raise ValueError("negative")
    return amount


def _stock(cells: tuple[object, ...], columns: dict[str, int]) -> int | None:
    if "stock" not in columns:
        return None
    return parse_stock(cell(cells, columns, "stock"))
