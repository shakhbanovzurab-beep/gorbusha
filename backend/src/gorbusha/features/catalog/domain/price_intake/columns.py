"""The table parser: a mapped header read row by row, bad rows quarantined."""

from dataclasses import dataclass, replace
from decimal import Decimal

from pydantic import ValidationError

from gorbusha.features.catalog.domain.price_intake.compose import RowSpec, make_row
from gorbusha.features.catalog.domain.price_intake.enums import Availability, PriceType, StockHint
from gorbusha.features.catalog.domain.price_intake.headers import (
    ColumnPlan,
    PriceColumn,
    heuristic_plan,
)
from gorbusha.features.catalog.domain.price_intake.models import (
    CanonicalRow,
    QuarantineEntry,
)
from gorbusha.features.catalog.domain.price_intake.regions import detect_region
from gorbusha.features.catalog.domain.price_intake.sheets import (
    CellValue,
    RawSheet,
    compact,
    text_of,
)
from gorbusha.features.catalog.domain.price_intake.values import (
    StockValue,
    parse_amount,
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
class _TableRow:
    """What one data row of a table produced."""

    rows: tuple[CanonicalRow, ...]
    quarantine: QuarantineEntry | None = None


@dataclass(frozen=True, slots=True)
class _TableInput:
    """One data row plus the plan that reads it."""

    sheet: RawSheet
    plan: ColumnPlan
    number: int
    cells: tuple[CellValue, ...]
    labels: list[str]
    default_year: int


def parse_table(sheet: RawSheet, plan: ColumnPlan, default_year: int) -> TableOutcome:
    """Read every data row of a mapped table; a bad row goes to quarantine, never away."""
    rows: list[CanonicalRow] = []
    rejected: list[QuarantineEntry] = []
    labels = _labels_of(sheet, plan)
    for number, cells in enumerate(sheet.rows[plan.header_row + 1 :], start=plan.header_row + 2):
        outcome = _table_row(_TableInput(sheet, plan, number, cells, labels, default_year))
        if outcome is None:
            continue
        rows.extend(outcome.rows)
        if outcome.quarantine is not None:
            rejected.append(outcome.quarantine)
    return TableOutcome(tuple(rows), tuple(rejected))


def _table_row(data: _TableInput) -> _TableRow | None:
    cells, plan = data.cells, data.plan
    name = text_of(_cell(cells, plan.name_column))
    if not any(text_of(cell) for cell in cells) or _header_like(data, name):
        return None
    payload = _payload(data.labels, cells, data.sheet.name, data.number)
    prices = _prices(cells, plan)
    stock = parse_stock(_cell(cells, plan.columns.get("stock")))
    if not name and not prices and stock.quantity is None:
        return None
    if not name:
        return _TableRow((), _reject(data.sheet.name, data.number, "name_missing", payload))
    if not prices:
        return _TableRow((), _reject(data.sheet.name, data.number, "price_missing", payload))
    return _offer_row(data, name, payload, prices, stock)


def _header_like(data: _TableInput, name: str) -> bool:
    return data.plan.name_column is not None and compact(name) == compact(
        data.labels[data.plan.name_column]
    )


def _offer_row(
    data: _TableInput,
    name: str,
    payload: dict[str, object],
    prices: list[tuple[Decimal, PriceType]],
    stock: StockValue,
) -> _TableRow:
    cells, plan = data.cells, data.plan
    region_hint = detect_region(text_of(_cell(cells, plan.columns.get("region"))))
    if region_hint is not None and region_hint.category_emoji:
        payload["category_emoji"] = region_hint.category_emoji
    category = text_of(_cell(cells, plan.columns.get("category")))
    if category:
        payload["category"] = category
    spec = RowSpec(
        raw_name=name,
        brand=text_of(_cell(cells, plan.columns.get("brand"))) or plan.sheet_brand,
        sheet_name=plan.sheet_brand or data.sheet.name,
        sku=text_of(_cell(cells, plan.columns.get("sku"))) or None,
        price=prices[0][0],
        price_type=prices[0][1],
        currency=_currency(cells, plan),
        region=None if region_hint is None else region_hint.code,
        stock_qty=stock.quantity,
        availability=_availability(stock.hint),
        delivery_date=parse_date(
            _cell(cells, plan.columns.get("delivery_date")), data.default_year
        ),
        raw_payload=payload,
    )
    rows: list[CanonicalRow] = []
    try:
        for price, price_type in prices:
            rows.append(make_row(replace(spec, price=price, price_type=price_type)))
    except (ValueError, ValidationError) as error:
        return _TableRow(
            (), _reject(data.sheet.name, data.number, "invalid_row", payload, str(error))
        )
    return _TableRow(tuple(rows))


def _labels_of(sheet: RawSheet, plan: ColumnPlan) -> list[str]:
    header = sheet.rows[plan.header_row] if plan.header_row < len(sheet.rows) else ()
    return [text_of(cell) or f"column_{index}" for index, cell in enumerate(header)]


def _prices(cells: tuple[CellValue, ...], plan: ColumnPlan) -> list[tuple[Decimal, PriceType]]:
    found: list[tuple[Decimal, PriceType]] = []
    for column in plan.price_columns:
        amount = parse_amount(_cell(cells, column.column))
        if amount is not None:
            found.append((amount, column.price_type))
    return found


def _cell(cells: tuple[CellValue, ...], position: int | None) -> CellValue:
    if position is None or position >= len(cells):
        return None
    return cells[position]


def _currency(cells: tuple[CellValue, ...], plan: ColumnPlan) -> str:
    explicit = parse_currency(_cell(cells, plan.columns.get("currency")))
    return explicit or plan.default_currency


def _availability(hint: StockHint) -> Availability:
    if hint in (StockHint.PREORDER, StockHint.OUT_OF_STOCK):
        return Availability.PREORDER
    return Availability.IN_STOCK


def _payload(
    labels: list[str], cells: tuple[CellValue, ...], sheet: str, row: int
) -> dict[str, object]:
    values = {
        (labels[index] if index < len(labels) else f"column_{index}"): text_of(cell)
        for index, cell in enumerate(cells)
        if text_of(cell)
    }
    return {"source_sheet": sheet, "source_row": row, "cells": values}


def _reject(
    sheet: str, row: int, code: str, payload: dict[str, object], detail: str | None = None
) -> QuarantineEntry:
    return QuarantineEntry(
        sheet=sheet,
        row=row,
        code=code,
        detail=None if detail is None else detail[:1000],
        raw_payload={key: str(value) for key, value in payload.items()},
    )
