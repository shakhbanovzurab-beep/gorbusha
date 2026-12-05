"""The orchestrator: route each sheet, parse it and keep bad rows in quarantine."""

import asyncio
import re
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Final

import structlog

from gorbusha.features.catalog.application.price_intake.contracts import (
    SheetMapper,
    SupplierContext,
    TextExtractor,
    WorkbookReader,
)
from gorbusha.features.catalog.domain.price_intake.blocks import BlockContext, parse_blocks
from gorbusha.features.catalog.domain.price_intake.columns import (
    heuristic_plan,
    parse_table,
)
from gorbusha.features.catalog.domain.price_intake.enums import (
    Availability,
    PriceType,
    SheetKind,
)
from gorbusha.features.catalog.domain.price_intake.inline import (
    TextContext,
    parse_text_sheet,
)
from gorbusha.features.catalog.domain.price_intake.models import (
    CanonicalRow,
    QuarantineEntry,
    SheetResult,
)
from gorbusha.features.catalog.domain.price_intake.routing import classify_sheet
from gorbusha.features.catalog.domain.price_intake.sheets import RawSheet, WorkbookData

log = structlog.stdlib.get_logger(__name__)
YEAR_IN_NAME: Final[re.Pattern[str]] = re.compile(r"(?<!\d)(?P<year>20\d{2})(?!\d)")
SHORT_DATE: Final[re.Pattern[str]] = re.compile(r"\b\d{1,2}\.\d{1,2}\.(?P<year>\d{2})\b")


@dataclass(frozen=True, slots=True)
class FileResult:
    """Everything one workbook produced."""

    filename: str
    sheets: tuple[SheetResult, ...]
    fatal: str | None = None

    @property
    def rows(self) -> tuple[CanonicalRow, ...]:
        """Every canonical row of the file."""
        return tuple(row for sheet in self.sheets for row in sheet.rows)

    @property
    def quarantine(self) -> tuple[QuarantineEntry, ...]:
        """Every rejected row of the file."""
        return tuple(entry for sheet in self.sheets for entry in sheet.quarantine)

    def summary(self) -> dict[str, Any]:
        """Counters for logs, tests and the operator report."""
        kinds = Counter(sheet.kind.value for sheet in self.sheets)
        codes = Counter(entry.code for entry in self.quarantine)
        return {
            "filename": self.filename,
            "sheets": len(self.sheets),
            "parsed": len(self.rows),
            "quarantined": len(self.quarantine),
            "fatal": self.fatal,
            "kinds": dict(kinds),
            "quarantine_codes": dict(codes),
            "llm_sheets": sum(1 for sheet in self.sheets if sheet.used_llm),
            "cache_hits": sum(1 for sheet in self.sheets if sheet.cache_hit),
        }


class PriceIntakePipeline:
    """A universal price-list pipeline with an optional LLM only where it pays."""

    def __init__(
        self,
        reader: WorkbookReader,
        mapper: SheetMapper | None = None,
        extractor: TextExtractor | None = None,
        *,
        today: date | None = None,
    ) -> None:
        self._reader = reader
        self._mapper = mapper
        self._extractor = extractor
        self._today = today or datetime.now(UTC).date()

    async def parse_file(self, path: Path) -> FileResult:
        """Parse one workbook from disk without failing the file because of one row."""
        workbook = await asyncio.to_thread(self._reader.read, path)
        return await self._parse_workbook(workbook, path.stem)

    async def parse_bytes(self, filename: str, data: bytes) -> FileResult:
        """Parse an uploaded workbook held in memory; the filename stays as context."""
        workbook = await asyncio.to_thread(self._reader.read_bytes, filename, data)
        return await self._parse_workbook(workbook, Path(filename).stem)

    async def _parse_workbook(self, workbook: WorkbookData, supplier: str) -> FileResult:
        context = SupplierContext(
            filename=workbook.filename,
            supplier=supplier,
            default_year=_year_of(workbook.filename, self._today.year),
        )
        results = [await self._parse_sheet(sheet, context) for sheet in workbook.sheets]
        return FileResult(
            filename=workbook.filename,
            sheets=tuple(results),
            fatal=None if workbook.sheets else "empty_workbook",
        )

    async def aclose(self) -> None:
        """Close model pools owned by the adapters, when the deployment has them."""
        for adapter in (self._mapper, self._extractor):
            close = getattr(adapter, "aclose", None)
            if close is not None:
                await close()

    async def _parse_sheet(self, sheet: RawSheet, context: SupplierContext) -> SheetResult:
        kind = classify_sheet(sheet)
        try:
            return await self._dispatch(sheet, context, kind)
        except Exception as error:  # одна сломанная страница не роняет файл
            log.exception(
                "Лист прайса не разобран, строки отправлены в карантин",
                filename=context.filename,
                sheet=sheet.name,
                error_type=type(error).__name__,
            )
            return _failed_sheet(sheet, kind)

    async def _dispatch(
        self, sheet: RawSheet, context: SupplierContext, kind: SheetKind
    ) -> SheetResult:
        table_context = _parse_context(context)
        if kind is SheetKind.TABLE:
            return await self._table(sheet, context)
        if kind is SheetKind.BLOCKS:
            outcome = parse_blocks(
                sheet,
                BlockContext(
                    default_year=context.default_year,
                    price_type=table_context.price_type,
                    availability=table_context.availability,
                ),
            )
            return SheetResult(
                sheet=sheet.name,
                kind=kind,
                rows=outcome.rows,
                quarantine=outcome.quarantine,
            )
        return await self._text(sheet, context, table_context)

    async def _table(self, sheet: RawSheet, context: SupplierContext) -> SheetResult:
        heuristic = heuristic_plan(sheet)
        mapping = (
            await self._mapper.plan_for(sheet, heuristic, context)
            if self._mapper is not None
            else None
        )
        plan = mapping.plan if mapping is not None and mapping.plan is not None else heuristic
        if plan is None:
            return _failed_sheet(sheet, SheetKind.TABLE, "no_column_mapping")
        outcome = parse_table(sheet, plan, context.default_year)
        return SheetResult(
            sheet=sheet.name,
            kind=SheetKind.TABLE,
            rows=outcome.rows,
            quarantine=outcome.quarantine,
            fingerprint=None,
            used_llm=bool(mapping is not None and mapping.source == "llm"),
            cache_hit=bool(mapping is not None and mapping.source == "cache"),
        )

    async def _text(
        self, sheet: RawSheet, context: SupplierContext, parse_context: TextContext
    ) -> SheetResult:
        if self._extractor is not None:
            outcome = await self._extractor.extract(sheet, context)
            return SheetResult(
                sheet=sheet.name,
                kind=SheetKind.TEXT,
                rows=outcome.rows,
                quarantine=outcome.quarantine,
                used_llm=outcome.used_llm,
                cache_hit=outcome.cache_hit,
            )
        fallback = parse_text_sheet(sheet, parse_context)
        return SheetResult(
            sheet=sheet.name,
            kind=SheetKind.TEXT,
            rows=fallback.rows,
            quarantine=fallback.quarantine,
        )


def _parse_context(context: SupplierContext) -> TextContext:
    lowered = context.filename.casefold()
    if "предзаказ" in lowered or "preorder" in lowered:
        return TextContext(
            default_year=context.default_year,
            price_type=PriceType.PREORDER,
            availability=Availability.PREORDER,
        )
    return TextContext(default_year=context.default_year)


def _year_of(filename: str, fallback: int) -> int:
    match = YEAR_IN_NAME.search(filename)
    if match is not None:
        return int(match.group("year"))
    short = SHORT_DATE.search(filename)
    if short is not None:
        return 2000 + int(short.group("year"))
    return fallback


def _failed_sheet(sheet: RawSheet, kind: SheetKind, code: str = "sheet_failed") -> SheetResult:
    quarantine = tuple(
        QuarantineEntry(
            sheet=sheet.name,
            row=number,
            code=code,
            raw_payload={"line": " ".join(sheet.values(row))[:1000]},
        )
        for number, row in sheet.filled_rows()
    )
    return SheetResult(sheet=sheet.name, kind=kind, quarantine=quarantine, fatal=code)


__all__ = ["FileResult", "PriceIntakePipeline"]
