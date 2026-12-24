"""Ports and value types the price-intake pipeline is built from."""

from dataclasses import dataclass
from typing import Protocol

from gorbusha.features.catalog.domain.price_intake.columns import ColumnPlan
from gorbusha.features.catalog.domain.price_intake.models import (
    CanonicalRow,
    QuarantineEntry,
    SheetResult,
)
from gorbusha.features.catalog.domain.price_intake.sheet_plan import SheetPlan
from gorbusha.features.catalog.domain.price_intake.sheets import RawSheet, WorkbookData


class WorkbookReadError(RuntimeError):
    """The file has nothing to read; the code says why (empty, a picture, a scan, unknown)."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class SupplierContext:
    """Where a file came from and which year undated prices refer to."""

    filename: str
    supplier: str
    default_year: int


@dataclass(frozen=True, slots=True)
class MappingOutcome:
    """A sheet plan and where it came from: llm, cache or the deterministic fallback."""

    plan: SheetPlan | None
    source: str = "heuristic"


@dataclass(frozen=True, slots=True)
class TextOutcome:
    """Rows and rejections of one free-text sheet."""

    rows: tuple[CanonicalRow, ...] = ()
    quarantine: tuple[QuarantineEntry, ...] = ()
    used_llm: bool = False
    cache_hit: bool = False


class WorkbookReader(Protocol):
    """Reads an uploaded file of any supported format into sheets of cells."""

    async def read(self, filename: str, data: bytes) -> WorkbookData: ...


class ExportReader(Protocol):
    """Reads an accounting system's own export: it states every field, nothing is guessed."""

    def read(self, data: bytes) -> SheetResult | None:
        """The export's rows; None when the file is something else."""
        ...


class SheetMapper(Protocol):
    """Analyzes any sheet into a layout plan, using a cache or a model."""

    async def plan_for(
        self, sheet: RawSheet, heuristic: ColumnPlan | None, context: SupplierContext
    ) -> MappingOutcome: ...


class TextExtractor(Protocol):
    """Reads lines with a model: a text-layout sheet, or rows the code could not read."""

    async def extract(self, sheet: RawSheet, context: SupplierContext) -> TextOutcome: ...

    async def read_lines(
        self,
        sheet: str,
        lines: tuple[tuple[int, str], ...],
        context: SupplierContext,
        own: frozenset[int] | None = None,
    ) -> TextOutcome:
        """The offers of these lines; with `own`, lines outside it are only context."""
        ...
