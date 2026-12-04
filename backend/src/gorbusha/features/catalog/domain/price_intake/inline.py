"""The free-text parser: one line, one product offer."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from pydantic import ValidationError

from gorbusha.features.catalog.domain.price_intake.compose import RowSpec, make_row
from gorbusha.features.catalog.domain.price_intake.enums import Availability, PriceType
from gorbusha.features.catalog.domain.price_intake.models import (
    CanonicalRow,
    QuarantineEntry,
)
from gorbusha.features.catalog.domain.price_intake.products import looks_like_sku
from gorbusha.features.catalog.domain.price_intake.regions import (
    RegionHint,
    detect_region,
    strip_region,
)
from gorbusha.features.catalog.domain.price_intake.sheets import (
    RawSheet,
    clean_text,
    text_of,
)
from gorbusha.features.catalog.domain.price_intake.values import (
    split_date_prefix,
    trailing_amount,
)


@dataclass(frozen=True, slots=True)
class TextContext:
    """What the text parser needs from the file and the router."""

    default_year: int
    price_type: PriceType = PriceType.RETAIL
    availability: Availability = Availability.IN_STOCK
    sheet_brand: str | None = None


@dataclass(frozen=True, slots=True)
class InlineMatch:
    """One product line with its price and optional markers."""

    name: str
    price: Decimal
    region: RegionHint | None = None
    sku: str | None = None
    delivery_date: date | None = None


@dataclass(frozen=True, slots=True)
class TextOutcome:
    """Rows and rejections of one free-text sheet."""

    rows: tuple[CanonicalRow, ...]
    quarantine: tuple[QuarantineEntry, ...]


def parse_inline_line(line: str, default_year: int) -> InlineMatch | None:
    """Recognise `15 128GB Black 🇮🇳 51 700` and similar lines."""
    split = trailing_amount(line)
    if split is None:
        return None
    prefix, price = split
    delivery, prefix = split_date_prefix(prefix, default_year)
    region = detect_region(prefix)
    name = strip_region(prefix)
    sku: str | None = None
    tokens = name.split()
    if tokens and looks_like_sku(tokens[-1]):
        sku = tokens[-1]
        name = " ".join(tokens[:-1])
    cleaned = clean_text(name)
    if not cleaned:
        return None
    return InlineMatch(cleaned, price, region, sku, delivery)


def parse_text_sheet(sheet: RawSheet, context: TextContext) -> TextOutcome:
    """Read every non-empty line; a line without a recognisable price is quarantined."""
    rows: list[CanonicalRow] = []
    rejected: list[QuarantineEntry] = []
    for number, cells in sheet.filled_rows():
        line = " ".join(_unique(sheet.values(cells)))
        match = parse_inline_line(line, context.default_year)
        if match is None:
            rejected.append(_reject(sheet.name, number, "no_price", line))
            continue
        try:
            rows.append(
                make_row(
                    RowSpec(
                        raw_name=line,
                        name=match.name,
                        brand=context.sheet_brand,
                        sheet_name=sheet.name,
                        sku=match.sku,
                        price=match.price,
                        price_type=context.price_type,
                        region=None if match.region is None else match.region.code,
                        availability=context.availability,
                        delivery_date=match.delivery_date,
                        raw_payload={
                            "source_sheet": sheet.name,
                            "source_row": number,
                            "line": line,
                        },
                    )
                )
            )
        except (ValueError, ValidationError) as error:
            rejected.append(_reject(sheet.name, number, "invalid_row", line, str(error)))
    return TextOutcome(tuple(rows), tuple(rejected))


def _unique(values: tuple[str, ...]) -> list[str]:
    seen: list[str] = []
    for value in values:
        text = clean_text(value)
        if text and (not seen or seen[-1] != text):
            seen.append(text)
    return seen


def _reject(
    sheet: str, row: int, code: str, line: str, detail: str | None = None
) -> QuarantineEntry:
    return QuarantineEntry(
        sheet=sheet,
        row=row,
        code=code,
        detail=None if detail is None else detail[:1000],
        raw_payload={"line": text_of(line)},
    )
