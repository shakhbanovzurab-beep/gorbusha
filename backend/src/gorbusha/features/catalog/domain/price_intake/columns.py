"""The table parser: a mapped header read row by row, bad rows quarantined.

A row that only names a section (for example an Apple smartphones header across the table,
no amount) is not a bad row: it becomes the category of the rows under it. A row with a stock
and no price is kept for stock lists. Each price column gives its own canonical row of the
same source row.
"""

from dataclasses import dataclass, replace
from decimal import Decimal

from pydantic import ValidationError

from gorbusha.features.catalog.domain.price_intake.amounts import parse_money
from gorbusha.features.catalog.domain.price_intake.compose import RowSpec, make_row
from gorbusha.features.catalog.domain.price_intake.enums import Availability, PriceType, StockHint
from gorbusha.features.catalog.domain.price_intake.headers import (
    ColumnPlan,
    PriceColumn,
    heuristic_plan,
)
from gorbusha.features.catalog.domain.price_intake.models import CanonicalRow, QuarantineEntry
from gorbusha.features.catalog.domain.price_intake.products import ram_storage
from gorbusha.features.catalog.domain.price_intake.regions import detect_region
from gorbusha.features.catalog.domain.price_intake.sheets import (
    CellValue,
    RawSheet,
    compact,
    text_of,
)
from gorbusha.features.catalog.domain.price_intake.values import (
    StockValue,
    parse_currency,
    parse_date,
    parse_stock,
)

__all__ = ["ColumnPlan", "PriceColumn", "TableOutcome", "heuristic_plan", "parse_table"]


@dataclass(frozen=True, slots=True)
class TableOutcome:
    """Rows and rejections of one table sheet."""

    rows: tuple[CanonicalRow, ...]
    quarantine: tuple[QuarantineEntry, ...]


@dataclass(frozen=True, slots=True)
class _Line:
    """One data row with the plan that reads it and the section it sits in."""

    sheet: RawSheet
    plan: ColumnPlan
    number: int
    cells: tuple[CellValue, ...]
    labels: list[str]
    section: str | None
    default_year: int


def parse_table(sheet: RawSheet, plan: ColumnPlan, default_year: int) -> TableOutcome:
    """Read every data row of a mapped table; a bad row goes to quarantine, never away."""
    rows: list[CanonicalRow] = []
    rejected: list[QuarantineEntry] = []
    labels = _labels_of(sheet, plan)
    section: str | None = None
    for number, cells in enumerate(sheet.rows[plan.header_row + 1 :], start=plan.header_row + 2):
        texts = [text_of(cell) for cell in cells if text_of(cell)]
        if not texts:
            continue
        if _is_section(cells, plan, texts):
            section = texts[0][:120]
            continue
        line = _Line(sheet, plan, number, cells, labels, section, default_year)
        made, problem = _table_row(line)
        rows.extend(made)
        if problem is not None:
            rejected.append(problem)
    return TableOutcome(tuple(rows), tuple(rejected))


def _is_section(cells: tuple[CellValue, ...], plan: ColumnPlan, texts: list[str]) -> bool:
    """One text across the row, no amount in any price column: a heading, not an offer."""
    if len(set(texts)) != 1 or len(texts[0]) > 120:
        return False
    return not any(parse_money(_cell(cells, column.column)) for column in plan.price_columns)


def _table_row(line: _Line) -> tuple[tuple[CanonicalRow, ...], QuarantineEntry | None]:
    cells, plan = line.cells, line.plan
    name = text_of(_cell(cells, plan.name_column))
    if _header_like(line, name):
        return (), None
    payload = _payload(line)
    prices = _prices(cells, plan)
    stock = parse_stock(_cell(cells, plan.columns.get("stock")))
    if not name:
        return (), _reject(line, "name_missing", payload)
    if not prices and stock.quantity is None:
        return (), _reject(line, "price_missing", payload)
    spec = _spec(line, name, payload, stock)
    variants: list[tuple[Decimal | None, PriceType, str]] = [*prices] or [
        (None, PriceType.BASE, spec.currency)
    ]
    try:
        made = tuple(
            _with_columns(
                make_row(replace(spec, price=price, price_type=kind, currency=currency)), line
            )
            for price, kind, currency in variants
        )
    except (ValueError, ValidationError) as error:
        return (), _reject(line, "invalid_row", payload, str(error))
    return made, None


def _with_columns(row: CanonicalRow, line: _Line) -> CanonicalRow:
    """Memory and colour from their own columns where the name does not state them."""
    cells, plan = line.cells, line.plan
    storage = text_of(_cell(cells, plan.columns.get("storage")))
    color = text_of(_cell(cells, plan.columns.get("color")))
    updates: dict[str, object] = {}
    if row.storage_gb is None and storage:
        ram, size = ram_storage(storage if any(c.isalpha() for c in storage) else f"{storage}GB")
        if size is not None and size <= 8192:
            updates["storage_gb"] = size
        if row.ram_gb is None and ram is not None:
            updates["ram_gb"] = ram
    if row.color is None and color:
        updates["color"] = color[:120]
    return row.model_copy(update=updates) if updates else row


def _spec(line: _Line, name: str, payload: dict[str, object], stock: StockValue) -> RowSpec:
    cells, plan = line.cells, line.plan
    region_hint = detect_region(text_of(_cell(cells, plan.columns.get("region"))))
    if region_hint is not None and region_hint.category_emoji:
        payload["category_emoji"] = region_hint.category_emoji
    sku = text_of(_cell(cells, plan.columns.get("sku")))
    barcode = text_of(_cell(cells, plan.columns.get("barcode")))
    return RowSpec(
        raw_name=name,
        price=None,
        price_type=PriceType.BASE,
        brand=text_of(_cell(cells, plan.columns.get("brand"))) or plan.sheet_brand,
        sheet_name=plan.sheet_brand or line.sheet.name,
        sku=(sku or barcode or None),
        currency=_currency(cells, plan),
        region=None if region_hint is None else region_hint.code,
        stock_qty=stock.quantity,
        availability=_availability(stock.hint),
        delivery_date=parse_date(
            _cell(cells, plan.columns.get("delivery_date")), line.default_year
        ),
        category=text_of(_cell(cells, plan.columns.get("category")))
        or line.section
        or plan.sheet_category,
        supplier=text_of(_cell(cells, plan.columns.get("supplier"))) or None,
        raw_payload=payload,
    )


def _header_like(line: _Line, name: str) -> bool:
    column = line.plan.name_column
    return (
        column is not None
        and column < len(line.labels)
        and compact(name) == compact(line.labels[column])
    )


def _labels_of(sheet: RawSheet, plan: ColumnPlan) -> list[str]:
    header = sheet.rows[plan.header_row] if plan.header_row < len(sheet.rows) else ()
    return [text_of(cell) or f"column_{index}" for index, cell in enumerate(header)]


def _prices(cells: tuple[CellValue, ...], plan: ColumnPlan) -> list[tuple[Decimal, PriceType, str]]:
    found: list[tuple[Decimal, PriceType, str]] = []
    row_currency = parse_currency(_cell(cells, plan.columns.get("currency")))
    for column in plan.price_columns:
        parsed = parse_money(_cell(cells, column.column))
        if parsed is not None:
            amount, printed = parsed
            currency = printed or column.currency or row_currency or plan.default_currency
            found.append((amount, column.price_type, currency))
    return found


def _cell(cells: tuple[CellValue, ...], position: int | None) -> CellValue:
    if position is None or position >= len(cells):
        return None
    return cells[position]


def _currency(cells: tuple[CellValue, ...], plan: ColumnPlan) -> str:
    explicit = parse_currency(_cell(cells, plan.columns.get("currency")))
    return explicit or plan.default_currency


def _availability(hint: StockHint) -> Availability:
    return Availability.PREORDER if hint is StockHint.PREORDER else Availability.IN_STOCK


def _payload(line: _Line) -> dict[str, object]:
    values = {
        (line.labels[index] if index < len(line.labels) else f"column_{index}"): text_of(cell)
        for index, cell in enumerate(line.cells)
        if text_of(cell)
    }
    return {"source_sheet": line.sheet.name, "source_row": line.number, "cells": values}


def _reject(
    line: _Line, code: str, payload: dict[str, object], detail: str | None = None
) -> QuarantineEntry:
    return QuarantineEntry(
        sheet=line.sheet.name,
        row=line.number,
        code=code,
        detail=None if detail is None else detail[:1000],
        raw_payload={key: str(value) for key, value in payload.items()},
    )
