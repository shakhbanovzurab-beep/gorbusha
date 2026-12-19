"""Choosing how a sheet is parsed from a sample of its first rows."""

from typing import Final

from gorbusha.features.catalog.domain.price_intake.amounts import parse_amount
from gorbusha.features.catalog.domain.price_intake.columns import heuristic_plan
from gorbusha.features.catalog.domain.price_intake.enums import SheetKind
from gorbusha.features.catalog.domain.price_intake.regions import detect_region
from gorbusha.features.catalog.domain.price_intake.sheets import CellValue, RawSheet, text_of
from gorbusha.features.catalog.domain.price_intake.values import (
    parse_date,
    split_date_prefix,
    trailing_amount,
)

SAMPLE: Final = 30
BLOCK_SHARE: Final = 0.2
TEXT_SHARE: Final = 0.6
TABLE_SHARE: Final = 0.35


def classify_sheet(sheet: RawSheet) -> SheetKind:
    """Route a sheet to the table, block or free-text parser."""
    kind = SheetKind.TEXT
    if heuristic_plan(sheet) is not None:
        kind = SheetKind.TABLE
    else:
        rows = [row for _, row in sheet.filled_rows()[:SAMPLE]]
        total = len(rows)
        if total:
            date_offers = sum(1 for row in rows if _date_offer(row))
            inline_offers = sum(1 for row in rows if _inline_offer(row))
            multi_column = sum(1 for row in rows if len(set(sheet.values(row))) >= 2)
            kind = _kind_of(rows, date_offers, inline_offers, multi_column, total)
    return kind


def _kind_of(
    rows: list[tuple[CellValue, ...]],
    date_offers: int,
    inline_offers: int,
    multi_column: int,
    total: int,
) -> SheetKind:
    if date_offers >= 1 and date_offers >= total * BLOCK_SHARE:
        return SheetKind.BLOCKS
    if inline_offers >= total * TEXT_SHARE and date_offers < total * BLOCK_SHARE:
        return SheetKind.TEXT
    if multi_column >= total * TABLE_SHARE and any(_amount_in(row) for row in rows):
        return SheetKind.TABLE
    if inline_offers > 0 and date_offers == 0:
        return SheetKind.TEXT
    return SheetKind.BLOCKS if multi_column > 0 else SheetKind.TEXT


def _date_offer(row: tuple[CellValue, ...]) -> bool:
    texts = [text_of(cell) for cell in row if text_of(cell)]
    if not texts:
        return False
    if len(texts) == 1:
        has_date = (
            parse_date(texts[0], 2000) is not None
            or split_date_prefix(texts[0], 2000)[0] is not None
        )
        return (
            has_date
            and detect_region(texts[0]) is not None
            and trailing_amount(texts[0]) is not None
        )
    dates = [text for text in texts if parse_date(text, 2000) is not None]
    regions = [text for text in texts if detect_region(text) is not None]
    return bool(dates) and bool(regions) and any(parse_amount(cell) is not None for cell in row)


def _inline_offer(row: tuple[CellValue, ...]) -> bool:
    texts = [text_of(cell) for cell in row if text_of(cell)]
    if len(texts) != 1:
        return False
    if parse_date(texts[0], 2000) is not None:
        return False
    return trailing_amount(texts[0]) is not None


def _amount_in(row: tuple[CellValue, ...]) -> bool:
    return any(parse_amount(cell) is not None for cell in row)
