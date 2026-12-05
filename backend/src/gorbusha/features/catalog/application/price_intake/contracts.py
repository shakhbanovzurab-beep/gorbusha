"""Ports and value types the price-intake pipeline is built from."""

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from gorbusha.features.catalog.domain.price_intake.columns import ColumnPlan
from gorbusha.features.catalog.domain.price_intake.models import (
    CanonicalRow,
    QuarantineEntry,
)
from gorbusha.features.catalog.domain.price_intake.sheets import RawSheet, WorkbookData


@dataclass(frozen=True, slots=True)
class SupplierContext:
    """Where a file came from and which year undated prices refer to."""

    filename: str
    supplier: str
    default_year: int


@dataclass(frozen=True, slots=True)
class MappingOutcome:
    """A column plan and where it came from: llm, cache or the deterministic fallback."""

    plan: ColumnPlan | None
    source: str = "heuristic"


@dataclass(frozen=True, slots=True)
class TextOutcome:
    """Rows and rejections of one free-text sheet."""

    rows: tuple[CanonicalRow, ...] = ()
    quarantine: tuple[QuarantineEntry, ...] = ()
    used_llm: bool = False
    cache_hit: bool = False


class WorkbookReader(Protocol):
    """Reads a workbook, from a path or from the bytes of an upload."""

    def read(self, path: Path) -> WorkbookData: ...

    def read_bytes(self, filename: str, data: bytes) -> WorkbookData: ...


class SheetMapper(Protocol):
    """Returns a column plan for a table sheet, using a cache or a model."""

    async def plan_for(
        self, sheet: RawSheet, heuristic: ColumnPlan | None, context: SupplierContext
    ) -> MappingOutcome: ...


class TextExtractor(Protocol):
    """Turns a free-text sheet into canonical rows, with a deterministic fallback."""

    async def extract(self, sheet: RawSheet, context: SupplierContext) -> TextOutcome: ...
