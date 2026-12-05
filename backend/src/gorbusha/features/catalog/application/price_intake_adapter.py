"""The bridge from the universal intake to the catalogue importer's parsed rows.

The upload path keeps its `ParseResult`, so the write side, matching and quarantine
behaviour do not change. The difference is that every sheet of the workbook is now read,
not only the first sheet with a header. CSV keeps the old reader as a compatibility path.
"""

from typing import Final

from gorbusha.features.catalog.domain.imports import (
    MAX_ERRORS,
    ParsedRow,
    ParseResult,
    PriceListKind,
    RowError,
    parse_price_list,
)
from gorbusha.features.catalog.domain.places import OfferPlace, PlaceCategory, PlaceKind
from gorbusha.features.catalog.domain.price_intake.enums import PriceType
from gorbusha.features.catalog.domain.price_intake.models import CanonicalRow
from gorbusha.features.catalog.domain.products import storage_of
from gorbusha.features.catalog.infrastructure.price_intake.build import build_price_intake
from gorbusha.features.catalog.infrastructure.price_intake.settings import PriceParserSettings
from gorbusha.features.catalog.infrastructure.price_intake.workbook import WorkbookReadError
from gorbusha.features.catalog.infrastructure.readers import (
    UnreadablePriceListError,
    read_sheets,
)

PREFERRED_PRICES: Final = {
    PriceListKind.PRICE: (
        PriceType.RETAIL,
        PriceType.PURCHASE,
        PriceType.WHOLESALE,
        PriceType.PREORDER,
    ),
    PriceListKind.PREORDER: (PriceType.PREORDER, PriceType.RETAIL),
    PriceListKind.STOCK: (PriceType.RETAIL, PriceType.PURCHASE, PriceType.WHOLESALE),
}
CATEGORY_BY_EMOJI: Final = {
    "🎧": PlaceCategory.AUDIO,
    "👓": PlaceCategory.GLASSES,
    "⌚": PlaceCategory.WATCH,
    "🖱": PlaceCategory.MOUSE,
    "🖊": PlaceCategory.PEN,
}


async def parse_price_list_intake(
    filename: str,
    data: bytes,
    kind: PriceListKind,
    settings: PriceParserSettings | None = None,
) -> ParseResult:
    """Parse an uploaded Excel workbook through the universal pipeline."""
    if filename.casefold().endswith(".csv"):
        try:
            return parse_price_list(kind, read_sheets(filename, "", data))
        except UnreadablePriceListError as error:
            return ParseResult((), (), fatal=error.code)
    pipeline = build_price_intake(settings)
    try:
        result = await pipeline.parse_bytes(filename, data)
    except WorkbookReadError as error:
        return ParseResult((), (), fatal=error.code)
    finally:
        await pipeline.aclose()
    rows = _selected_rows(result.rows, kind)
    errors = tuple(
        RowError(row=entry.row, code=entry.code) for entry in result.quarantine[:MAX_ERRORS]
    )
    return ParseResult(
        rows=tuple(_parsed_row(row, kind) for row in rows),
        errors=errors,
        fatal="empty_file" if result.fatal == "empty_workbook" else result.fatal,
        skipped=len(result.quarantine),
    )


def _selected_rows(rows: tuple[CanonicalRow, ...], kind: PriceListKind) -> list[CanonicalRow]:
    for price_type in PREFERRED_PRICES[kind]:
        found = [row for row in rows if row.price_type is price_type]
        if found:
            return found
    return list(rows)


def _parsed_row(row: CanonicalRow, kind: PriceListKind) -> ParsedRow:
    name = _display_name(row)
    return ParsedRow(
        row=_row_number(row),
        name=name,
        brand=row.brand or "Без бренда",
        sku=row.sku,
        price=row.price,
        stock=_stock(row, kind),
        currency=row.currency,
        storage=storage_of(name),
        place=_place(row),
    )


def _display_name(row: CanonicalRow) -> str:
    if "line" not in row.raw_payload:
        return row.raw_name
    parts: list[str] = []
    if row.brand and not row.model.casefold().startswith(row.brand.casefold()):
        parts.append(row.brand)
    parts.append(row.model)
    if row.storage_gb:
        parts.append(_size(row.storage_gb))
    if row.color:
        parts.append(row.color)
    return " ".join(parts)


def _size(gigabytes: int) -> str:
    if gigabytes >= 1024 and gigabytes % 1024 == 0:
        return f"{gigabytes // 1024}TB"
    return f"{gigabytes}GB"


def _stock(row: CanonicalRow, kind: PriceListKind) -> int | None:
    if kind is PriceListKind.PREORDER:
        return 0
    if kind is PriceListKind.STOCK:
        return row.stock_qty if row.stock_qty is not None else 1
    return row.stock_qty


def _place(row: CanonicalRow) -> OfferPlace | None:
    emoji = row.raw_payload.get("category_emoji")
    if isinstance(emoji, str) and emoji:
        return OfferPlace(
            PlaceKind.CATEGORY,
            category=CATEGORY_BY_EMOJI.get(emoji, PlaceCategory.OTHER),
            emoji=emoji,
        )
    if row.region:
        return OfferPlace(PlaceKind.COUNTRY, code=row.region)
    return None


def _row_number(row: CanonicalRow) -> int:
    number = row.raw_payload.get("source_row")
    return number if isinstance(number, int) and number > 0 else 1


__all__ = ["parse_price_list_intake"]
