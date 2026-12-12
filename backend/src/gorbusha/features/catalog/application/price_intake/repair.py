"""The model reads the rows the code could not: the second pass over a table or block sheet.

A table row goes as `header: value` pairs, so the model knows which number is the price and
which the stock; a block line goes with the lines above it, which name its product. A row
the model reads leaves the quarantine; one it cannot read keeps its reason.
"""

from dataclasses import dataclass

from gorbusha.features.catalog.application.price_intake.contracts import (
    SupplierContext,
    TextExtractor,
)
from gorbusha.features.catalog.domain.price_intake.headers import ColumnPlan
from gorbusha.features.catalog.domain.price_intake.models import CanonicalRow, QuarantineEntry
from gorbusha.features.catalog.domain.price_intake.sheets import RawSheet, text_of

type Parsed = tuple[tuple[CanonicalRow, ...], tuple[QuarantineEntry, ...]]


@dataclass(frozen=True, slots=True)
class Repaired:
    """A sheet's rows after the model's pass, and what still could not be read."""

    rows: tuple[CanonicalRow, ...]
    quarantine: tuple[QuarantineEntry, ...]
    used_llm: bool = False
    cache_hit: bool = False


async def repaired(
    extractor: TextExtractor | None,
    sheet: RawSheet,
    context: SupplierContext,
    parsed: Parsed,
    plan: ColumnPlan | None = None,
) -> Repaired:
    """The code's rows and the model's reading of the rows the code left in quarantine."""
    rows, quarantine = parsed
    if extractor is None or not quarantine:
        return Repaired(rows, quarantine)
    own = frozenset(entry.row for entry in quarantine)
    lines = table_lines(sheet, plan) if plan is not None else plain_lines(sheet)
    read = await extractor.read_lines(sheet.name, lines, context, own)
    fixed = {_row_number(row) for row in read.rows}
    return Repaired(
        rows=(*rows, *read.rows),
        quarantine=tuple(entry for entry in quarantine if entry.row not in fixed),
        used_llm=read.used_llm,
        cache_hit=read.cache_hit,
    )


def table_lines(sheet: RawSheet, plan: ColumnPlan) -> tuple[tuple[int, str], ...]:
    """Each data row as `header: value | …`, numbered as in the workbook."""
    header = sheet.rows[plan.header_row] if plan.header_row < len(sheet.rows) else ()
    labels = [text_of(cell) or f"column {index + 1}" for index, cell in enumerate(header)]
    lines: list[tuple[int, str]] = []
    for number, cells in sheet.filled_rows():
        if number <= plan.header_row + 1:
            continue
        pairs = [
            f"{labels[index] if index < len(labels) else f'column {index + 1}'}: {text}"
            for index, cell in enumerate(cells)
            if (text := text_of(cell))
        ]
        lines.append((number, " | ".join(pairs)))
    return tuple(lines)


def plain_lines(sheet: RawSheet) -> tuple[tuple[int, str], ...]:
    """Each filled row as its non-empty cells, numbered as in the workbook."""
    return tuple((number, " ".join(sheet.values(cells))) for number, cells in sheet.filled_rows())


def _row_number(row: CanonicalRow) -> int:
    number = row.raw_payload.get("source_row")
    return number if isinstance(number, int) else 0
