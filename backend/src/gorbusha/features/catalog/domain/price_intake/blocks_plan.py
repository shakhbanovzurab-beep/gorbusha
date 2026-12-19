"""Parsing a block sheet by the column plan a model returned for it."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from pydantic import ValidationError

from gorbusha.features.catalog.domain.price_intake.amounts import parse_money
from gorbusha.features.catalog.domain.price_intake.compose import RowSpec, make_row
from gorbusha.features.catalog.domain.price_intake.enums import (
    Availability,
    PriceType,
    StockHint,
)
from gorbusha.features.catalog.domain.price_intake.models import (
    CanonicalRow,
    QuarantineEntry,
)
from gorbusha.features.catalog.domain.price_intake.regions import (
    RegionHint,
    detect_region,
)
from gorbusha.features.catalog.domain.price_intake.sheet_plan import SheetPlan
from gorbusha.features.catalog.domain.price_intake.sheets import (
    CellValue,
    RawSheet,
    clean_text,
    text_of,
)
from gorbusha.features.catalog.domain.price_intake.values import (
    parse_currency,
    parse_date,
    parse_stock,
)


@dataclass(frozen=True, slots=True)
class PlannedBlockContext:
    """What a planned block sheet needs from the file and routing."""

    default_year: int
    price_type: PriceType
    availability: Availability
    sheet_brand: str | None = None


@dataclass(frozen=True, slots=True)
class PlannedBlockOutcome:
    """Rows and rejections of a planned block sheet."""

    rows: tuple[CanonicalRow, ...]
    quarantine: tuple[QuarantineEntry, ...]


@dataclass(slots=True)
class _OfferState:
    """What one planned block sheet carries between its rows."""

    plan: SheetPlan
    context: PlannedBlockContext
    rejected: list[QuarantineEntry]
    heading: str | None = None


@dataclass(frozen=True, slots=True)
class _OfferFacts:
    """The non-price fields of one planned offer row."""

    date_value: date | None
    region: RegionHint | None
    quantity: int | None
    availability: Availability
    sku: str | None
    brand: str | None
    category: str | None
    supplier: str | None


def parse_planned_blocks(
    sheet: RawSheet, plan: SheetPlan, context: PlannedBlockContext
) -> PlannedBlockOutcome:
    """Read offer rows by mapped columns, taking product names from heading rows."""
    rows: list[CanonicalRow] = []
    state = _OfferState(plan, context, [])
    for number, cells in sheet.filled_rows():
        if _is_offer(cells, plan, context.default_year):
            rows.extend(_offer_rows(sheet, number, cells, state))
        else:
            found = _heading(cells)
            if found:
                state.heading = found
    return PlannedBlockOutcome(tuple(rows), tuple(state.rejected))


def _is_offer(cells: tuple[CellValue, ...], plan: SheetPlan, year: int) -> bool:
    if _prices(cells, plan):
        return True
    texts = {clean_text(text_of(cell)) for cell in cells if text_of(cell)}
    if len(texts) <= 1:
        return False
    date_value = parse_date(_cell(cells, plan.columns.get("delivery_date")), year)
    region = detect_region(text_of(_cell(cells, plan.columns.get("region"))))
    stock = parse_stock(_cell(cells, plan.columns.get("stock")))
    return (date_value is not None or region is not None) and (
        stock.quantity is not None or stock.hint is not StockHint.UNKNOWN
    )


def _offer_rows(
    sheet: RawSheet,
    number: int,
    cells: tuple[CellValue, ...],
    state: _OfferState,
) -> tuple[CanonicalRow, ...]:
    name = _name_of(cells, state)
    if not name:
        state.rejected.append(_reject(sheet.name, number, "orphan_offer", cells))
        return ()
    facts = _facts(cells, state)
    prices = _prices(cells, state.plan)
    if not prices:
        prices = [(None, state.context.price_type, state.plan.default_currency)]
    payload = {
        "source_sheet": sheet.name,
        "source_row": number,
        "cells": [text_of(cell) for cell in cells if text_of(cell)],
    }
    if facts.region is not None and facts.region.category_emoji:
        payload["category_emoji"] = facts.region.category_emoji
    made: list[CanonicalRow] = []
    for price, parsed_kind, currency in prices:
        context = state.context
        kind = PriceType.PREORDER if context.availability is Availability.PREORDER else parsed_kind
        try:
            made.append(
                make_row(
                    RowSpec(
                        raw_name=name,
                        brand=facts.brand or state.plan.sheet_brand or context.sheet_brand,
                        sheet_name=sheet.name,
                        sku=facts.sku,
                        price=price,
                        price_type=kind,
                        currency=currency,
                        region=None if facts.region is None else facts.region.code,
                        stock_qty=facts.quantity,
                        availability=facts.availability,
                        delivery_date=facts.date_value,
                        category=facts.category,
                        supplier=facts.supplier,
                        raw_payload=payload,
                    )
                )
            )
        except (ValueError, ValidationError) as error:
            state.rejected.append(_reject(sheet.name, number, "invalid_row", cells, str(error)))
    return tuple(made)


def _name_of(cells: tuple[CellValue, ...], state: _OfferState) -> str:
    name = text_of(_cell(cells, state.plan.columns.get("name")))
    return name or state.heading or ""


def _facts(cells: tuple[CellValue, ...], state: _OfferState) -> _OfferFacts:
    plan, context = state.plan, state.context
    stock = parse_stock(_cell(cells, plan.columns.get("stock")))
    availability = context.availability
    if stock.hint is StockHint.PREORDER and context.availability is not Availability.PREORDER:
        availability = Availability.PREORDER
    quantity = None if availability is Availability.PREORDER else stock.quantity
    region = detect_region(text_of(_cell(cells, plan.columns.get("region"))))
    category = text_of(_cell(cells, plan.columns.get("category"))) or plan.sheet_category
    return _OfferFacts(
        date_value=parse_date(
            _cell(cells, plan.columns.get("delivery_date")), context.default_year
        ),
        region=region,
        quantity=quantity,
        availability=availability,
        sku=_first_text(cells, plan.columns.get("sku"), plan.columns.get("barcode")),
        brand=text_of(_cell(cells, plan.columns.get("brand"))) or None,
        category=category or None,
        supplier=text_of(_cell(cells, plan.columns.get("supplier"))) or None,
    )


def _prices(
    cells: tuple[CellValue, ...], plan: SheetPlan
) -> list[tuple[Decimal | None, PriceType, str]]:
    row_currency = parse_currency(_cell(cells, plan.columns.get("currency")))
    found: list[tuple[Decimal | None, PriceType, str]] = []
    for column in plan.price_columns:
        parsed = parse_money(_cell(cells, column.column))
        if parsed is None:
            continue
        amount, printed = parsed
        currency = printed or column.currency or row_currency or plan.default_currency
        found.append((amount, column.price_type, currency))
    return found


def _first_text(cells: tuple[CellValue, ...], *columns: int | None) -> str | None:
    for column in columns:
        text = text_of(_cell(cells, column))
        if text:
            return text[:200]
    return None


def _heading(cells: tuple[CellValue, ...]) -> str:
    unique: list[str] = []
    for cell in cells:
        text = clean_text(text_of(cell))
        if text and text not in unique:
            unique.append(text)
    return " ".join(unique)


def _cell(cells: tuple[CellValue, ...], column: int | None) -> CellValue:
    if column is None or column >= len(cells):
        return None
    return cells[column]


def _reject(
    sheet: str, row: int, code: str, cells: tuple[CellValue, ...], detail: str | None = None
) -> QuarantineEntry:
    return QuarantineEntry(
        sheet=sheet,
        row=row,
        code=code,
        detail=None if detail is None else detail[:1000],
        raw_payload={"cells": [text_of(cell) for cell in cells if text_of(cell)]},
    )
