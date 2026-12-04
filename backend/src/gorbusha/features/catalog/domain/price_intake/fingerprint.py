"""Stable fingerprints of a sheet's structure and of a block of text."""

import hashlib
import json
from typing import Final

from gorbusha.features.catalog.domain.price_intake.models import CanonicalRow
from gorbusha.features.catalog.domain.price_intake.sheets import CellValue, RawSheet, text_of
from gorbusha.features.catalog.domain.price_intake.values import parse_amount

FINGERPRINT_VERSION: Final = "price-intake-v2"
SAMPLE_ROWS: Final = 30
HEADER_ROWS: Final = 3
CELL_LIMIT: Final = 80
TYPE_NAMES: Final = {
    "NoneType": "empty",
    "str": "text",
    "int": "number",
    "float": "number",
    "Decimal": "number",
    "bool": "bool",
    "date": "date",
    "datetime": "date",
}


def structure_fingerprint(sheet: RawSheet) -> str:
    """Hash the header, column types and width, not the changing data cells.

    Two uploads from one supplier with new prices keep the same fingerprint, so the cached
    column mapping is reused without asking a model again.
    """
    sample = [row for _, row in sheet.filled_rows()[:SAMPLE_ROWS]]
    width = max((len(row) for row in sample), default=sheet.width)
    head: list[list[str]] = []
    for row in sample:
        if len(head) >= HEADER_ROWS:
            break
        if _is_headline(row):
            head.append([_clip(text_of(cell)) for cell in row[:width]])
    types = []
    for column in range(width):
        counts: dict[str, int] = {}
        for row in sample:
            value = row[column] if column < len(row) else None
            name = TYPE_NAMES.get(type(value).__name__, "other")
            counts[name] = counts.get(name, 0) + 1
        types.append(dict(sorted(counts.items())))
    payload = {"version": FINGERPRINT_VERSION, "width": width, "head": head, "types": types}
    return _digest(payload)


def text_fingerprint(lines: tuple[tuple[int, str], ...], model: str) -> str:
    """Hash a batch of text lines and the model that read them."""
    payload = {
        "version": FINGERPRINT_VERSION,
        "model": model,
        "lines": [[row, _clip(text, 400)] for row, text in lines],
    }
    return _digest(payload)


def rows_digest(rows: tuple[CanonicalRow, ...]) -> str:
    """Hash canonical rows, for cache integrity checks."""
    payload = [row.model_dump(mode="json") for row in rows]
    return _digest(payload)


def _digest(payload: object) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()


def _is_headline(row: tuple[CellValue, ...]) -> bool:
    """A header-like row: it carries labels, not prices, quantities or dates."""
    texts = [text_of(cell) for cell in row if text_of(cell)]
    if not texts:
        return False
    return not any(parse_amount(cell) is not None for cell in row)


def _clip(value: str, limit: int = CELL_LIMIT) -> str:
    return value if len(value) <= limit else value[:limit]
