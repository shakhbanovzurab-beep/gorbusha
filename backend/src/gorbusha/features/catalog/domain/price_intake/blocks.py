"""The parent-child block parser: a product heading followed by offer lines."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from pydantic import ValidationError

from gorbusha.features.catalog.domain.price_intake.amounts import parse_amount
from gorbusha.features.catalog.domain.price_intake.compose import RowSpec, make_row
from gorbusha.features.catalog.domain.price_intake.enums import Availability, PriceType
from gorbusha.features.catalog.domain.price_intake.models import (
    CanonicalRow,
    QuarantineEntry,
)
from gorbusha.features.catalog.domain.price_intake.products import (
    looks_like_barcode,
    looks_like_sku,
)
from gorbusha.features.catalog.domain.price_intake.regions import (
    RegionHint,
    detect_region,
    strip_region,
)
from gorbusha.features.catalog.domain.price_intake.sheets import (
    CellValue,
    RawSheet,
    clean_text,
    text_of,
)
from gorbusha.features.catalog.domain.price_intake.values import (
    parse_date,
    split_date_prefix,
    trailing_amount,
)


@dataclass(frozen=True, slots=True)
class BlockContext:
    """What the block parser needs from the file and the router."""

    default_year: int
    price_type: PriceType
    availability: Availability
    sheet_brand: str | None = None


@dataclass(frozen=True, slots=True)
class OfferMatch:
    """One detected offer line inside a block sheet."""

    price: Decimal
    region: RegionHint | None = None
    delivery_date: date | None = None
    stock_qty: int | None = None
    sku: str | None = None
    name: str | None = None


@dataclass(frozen=True, slots=True)
class BlockOutcome:
    """Rows and rejections of one block sheet."""

    rows: tuple[CanonicalRow, ...]
    quarantine: tuple[QuarantineEntry, ...]


def parse_blocks(sheet: RawSheet, context: BlockContext) -> BlockOutcome:
    """Read headings and the offer lines below them, keeping every broken line aside."""
    rows: list[CanonicalRow] = []
    rejected: list[QuarantineEntry] = []
    current_name: str | None = None
    for number, cells in sheet.filled_rows():
        match = match_offer(cells, context.default_year)
        if match is not None:
            name = match.name or current_name
            if not name:
                rejected.append(_reject(sheet.name, number, "orphan_offer", cells))
                continue
            request = _RowInput(sheet, number, cells, name, match, context)
            row = _row(request, rejected)
            if row is not None:
                rows.append(row)
            continue
        if _looks_like_offer(cells, context.default_year):
            rejected.append(_reject(sheet.name, number, "offer_unparsed", cells))
            continue
        heading = " ".join(_unique(sheet.values(cells))).strip()
        if heading:
            current_name = heading
    return BlockOutcome(tuple(rows), tuple(rejected))


def match_offer(cells: tuple[CellValue, ...], default_year: int) -> OfferMatch | None:
    """Recognise a date/place/price offer line in a row of any shape."""
    values = [(index, text_of(cell)) for index, cell in enumerate(cells) if text_of(cell)]
    if not values:
        return None
    date_index, parsed_date = _date_cell(values, default_year)
    region_index, region = _region_cell(values)
    sku = _sku_before(values, date_index, region_index)
    price, quantity = _price_after(values, region_index, date_index)
    if price is None and len(values) == 1:
        price, quantity, inline = _inline(values[0][1], parsed_date, default_year)
        if price is not None:
            name = inline or _join_before(values, date_index, region_index, sku)
            return OfferMatch(price, region, parsed_date, quantity, sku, name or None)
    if price is None:
        return None
    name = _join_before(values, date_index, region_index, sku)
    return OfferMatch(
        price=price,
        region=region,
        delivery_date=parsed_date,
        stock_qty=quantity,
        sku=sku,
        name=name or None,
    )


@dataclass(frozen=True, slots=True)
class _RowInput:
    """One heading/offer pair ready to become a canonical row."""

    sheet: RawSheet
    number: int
    cells: tuple[CellValue, ...]
    name: str
    match: OfferMatch
    context: BlockContext


def _row(request: _RowInput, rejected: list[QuarantineEntry]) -> CanonicalRow | None:
    match = request.match
    payload = {
        "source_sheet": request.sheet.name,
        "source_row": request.number,
        "cells": [text_of(cell) for cell in request.cells if text_of(cell)],
    }
    if match.region is not None and match.region.category_emoji:
        payload["category_emoji"] = match.region.category_emoji
    try:
        return make_row(
            RowSpec(
                raw_name=request.name,
                brand=request.context.sheet_brand,
                sheet_name=request.sheet.name,
                sku=match.sku,
                price=match.price,
                price_type=request.context.price_type,
                region=None if match.region is None else match.region.code,
                stock_qty=match.stock_qty,
                availability=request.context.availability,
                delivery_date=match.delivery_date,
                raw_payload=payload,
            )
        )
    except (ValueError, ValidationError) as error:
        rejected.append(
            _reject(request.sheet.name, request.number, "invalid_row", request.cells, str(error))
        )
        return None


def _looks_like_offer(cells: tuple[CellValue, ...], default_year: int) -> bool:
    values = [text_of(cell) for cell in cells if text_of(cell)]
    if not values:
        return False
    if any(parse_date(value, default_year) is not None for value in values):
        return True
    for value in values:
        parsed, rest = split_date_prefix(value, default_year)
        if parsed is not None and rest.strip():
            return True
    if any(detect_region(value) is not None for value in values):
        return any(trailing_amount(value) is not None for value in values)
    return False


def _date_cell(values: list[tuple[int, str]], default_year: int) -> tuple[int | None, date | None]:
    for index, text in values:
        parsed = parse_date(text, default_year)
        if parsed is not None:
            return index, parsed
    for index, text in values:
        parsed, _ = split_date_prefix(text, default_year)
        if parsed is not None:
            return index, parsed
    return None, None


def _region_cell(values: list[tuple[int, str]]) -> tuple[int | None, RegionHint | None]:
    for index, text in values:
        hint = detect_region(text)
        if hint is not None:
            return index, hint
    return None, None


def _sku_before(
    values: list[tuple[int, str]], date_index: int | None, region_index: int | None
) -> str | None:
    limit = min(index for index in (date_index, region_index, len(values)) if index is not None)
    for index, text in values:
        if index < limit and (looks_like_sku(text) or looks_like_barcode(text)):
            return text
    return None


def _price_after(
    values: list[tuple[int, str]], region_index: int | None, date_index: int | None
) -> tuple[Decimal | None, int | None]:
    start = region_index if region_index is not None else date_index
    if start is None:
        candidates = [amount for _, text in values if (amount := parse_amount(text)) is not None]
        return (candidates[-1], None) if candidates else (None, None)
    amounts: list[Decimal] = []
    for index, text in values:
        if index <= start:
            continue
        amount = parse_amount(text)
        if amount is not None:
            amounts.append(amount)
    if not amounts:
        text = next((text for index, text in values if index == start), "")
        _, trailing = trailing_amount(text) or ("", None)
        return trailing, None
    price = amounts[0]
    quantity = (
        int(amounts[1]) if len(amounts) > 1 and amounts[1] == amounts[1].to_integral() else None
    )
    return price, quantity


def _inline(
    text: str,
    parsed_date: date | None,
    default_year: int,
) -> tuple[Decimal | None, int | None, str | None]:
    split = trailing_amount(text)
    if split is None:
        return None, None, None
    prefix, price = split
    if parsed_date is None:
        parsed_date, prefix = split_date_prefix(prefix, default_year)
    name = strip_region(prefix)
    name = _strip_sku(name)
    return price, None, clean_text(name) or None


def _strip_sku(text: str) -> str:
    tokens = text.split()
    if len(tokens) < 2:
        return text
    for index in range(len(tokens) - 1, -1, -1):
        if looks_like_sku(tokens[index]):
            return " ".join(tokens[:index] + tokens[index + 1 :])
    return text


def _join_before(
    values: list[tuple[int, str]],
    date_index: int | None,
    region_index: int | None,
    sku: str | None,
) -> str:
    markers = [index for index in (date_index, region_index) if index is not None]
    limit = min(markers) if markers else len(values)
    excluded = {index for index, text in values if sku is not None and text == sku}
    text = " ".join(
        _unique(text for index, text in values if index < limit and index not in excluded)
    )
    return clean_text(strip_region(text))


def _unique(values: Iterable[str]) -> list[str]:
    seen: list[str] = []
    for value in values:
        text = clean_text(value)
        if text and (not seen or seen[-1] != text):
            seen.append(text)
    return seen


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
