"""The orchestrator: read the file, route each sheet, parse it, let the model finish it.

Each sheet is a table, brand blocks or free text. The code reads what it can; a table's or a
block sheet's rows it could not read go to the model with their headers or the lines above
them as context, and a free-text sheet is read by the model outright. What neither reads
stays in quarantine with its reason, never silently away. One broken sheet never fails the
file.
"""

import re
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import PurePath
from typing import Any, Final

import structlog

from gorbusha.features.catalog.application.price_intake.contracts import (
    SheetMapper,
    SupplierContext,
    TextExtractor,
    WorkbookReader,
)
from gorbusha.features.catalog.application.price_intake.repair import repaired
from gorbusha.features.catalog.domain.price_intake.blocks import BlockContext, parse_blocks
from gorbusha.features.catalog.domain.price_intake.brands import sheet_brand, sheet_category
from gorbusha.features.catalog.domain.price_intake.columns import heuristic_plan, parse_table
from gorbusha.features.catalog.domain.price_intake.enums import (
    Availability,
    PriceType,
    SheetKind,
)
from gorbusha.features.catalog.domain.price_intake.inline import TextContext, parse_text_sheet
from gorbusha.features.catalog.domain.price_intake.models import (
    CanonicalRow,
    QuarantineEntry,
    SheetResult,
)
from gorbusha.features.catalog.domain.price_intake.routing import classify_sheet
from gorbusha.features.catalog.domain.price_intake.sheets import RawSheet, WorkbookData

log = structlog.stdlib.get_logger(__name__)
PREORDER_WORDS: Final = ("предзаказ", "preorder", "pre-order")
YEAR_IN_NAME: Final = re.compile(r"(?<!\d)(?P<year>20\d{2})(?!\d)")
SHORT_DATE: Final = re.compile(r"\b\d{1,2}\.\d{1,2}\.(?P<year>\d{2})\b")


@dataclass(frozen=True, slots=True)
class FileResult:
    """Everything one file produced."""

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
        """Counters for logs and the operator."""
        return {
            "sheets": len(self.sheets),
            "parsed": len(self.rows),
            "quarantined": len(self.quarantine),
            "fatal": self.fatal,
            "kinds": dict(Counter(sheet.kind.value for sheet in self.sheets)),
            "quarantine_codes": dict(Counter(entry.code for entry in self.quarantine)),
            "llm_sheets": sum(1 for sheet in self.sheets if sheet.used_llm),
            "cache_hits": sum(1 for sheet in self.sheets if sheet.cache_hit),
        }


class PriceIntakePipeline:
    """Reads any price list; the model works only where the code is unsure."""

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

    async def parse_bytes(self, filename: str, data: bytes) -> FileResult:
        """Parse an uploaded file held in memory; `WorkbookReadError` for an unreadable one."""
        workbook = await self._reader.read(filename, data)
        return await self.parse_workbook(workbook)

    async def parse_workbook(self, workbook: WorkbookData) -> FileResult:
        """Parse sheets already read, one after another."""
        context = SupplierContext(
            filename=workbook.filename,
            supplier=PurePath(workbook.filename).stem,
            default_year=year_of(workbook.filename, self._today.year),
        )
        results = [await self._sheet(sheet, context) for sheet in workbook.sheets]
        result = FileResult(
            filename=workbook.filename,
            sheets=tuple(results),
            fatal=None if workbook.sheets else "empty_workbook",
        )
        log.info("Прайс-лист разобран", **result.summary())
        return result

    async def _sheet(self, sheet: RawSheet, context: SupplierContext) -> SheetResult:
        kind = classify_sheet(sheet)
        try:
            return await self._dispatch(sheet, context, kind)
        except Exception as error:  # одна сломанная страница не роняет файл
            log.exception(
                "Лист прайса не разобран, строки отправлены в карантин",
                sheet=sheet.name,
                error_type=type(error).__name__,
            )
            return failed_sheet(sheet, kind)

    async def _dispatch(
        self, sheet: RawSheet, context: SupplierContext, kind: SheetKind
    ) -> SheetResult:
        if kind is SheetKind.TABLE:
            return await self._table(sheet, context)
        text_context = _text_context(context)
        if kind is SheetKind.BLOCKS:
            block_context = BlockContext(
                default_year=context.default_year,
                price_type=text_context.price_type,
                availability=text_context.availability,
                sheet_brand=sheet_brand(sheet.name),
            )
            outcome = parse_blocks(sheet, block_context)
            done = await repaired(
                self._extractor, sheet, context, (outcome.rows, outcome.quarantine)
            )
            return SheetResult(
                sheet=sheet.name, kind=kind, rows=done.rows, quarantine=done.quarantine,
                used_llm=done.used_llm, cache_hit=done.cache_hit,
            )  # fmt: skip
        return await self._free_text(sheet, context)

    async def _free_text(
        self, sheet: RawSheet, context: SupplierContext, code: str | None = None
    ) -> SheetResult:
        """A sheet read line by line: by the model when there is one, else by the code."""
        if self._extractor is not None:
            read = await self._extractor.extract(sheet, context)
            return SheetResult(
                sheet=sheet.name, kind=SheetKind.TEXT, rows=read.rows, quarantine=read.quarantine,
                used_llm=read.used_llm, cache_hit=read.cache_hit,
            )  # fmt: skip
        if code is not None:
            return failed_sheet(sheet, SheetKind.TABLE, code)
        fallback = parse_text_sheet(sheet, _text_context(context))
        return SheetResult(
            sheet=sheet.name, kind=SheetKind.TEXT, rows=fallback.rows,
            quarantine=fallback.quarantine,
        )  # fmt: skip

    async def _table(self, sheet: RawSheet, context: SupplierContext) -> SheetResult:
        heuristic = heuristic_plan(sheet)
        mapping = (
            await self._mapper.plan_for(sheet, heuristic, context)
            if self._mapper is not None
            else None
        )
        plan = mapping.plan if mapping is not None and mapping.plan is not None else heuristic
        if plan is None:
            return await self._free_text(sheet, context, "no_column_mapping")
        if plan.sheet_category is None:
            plan = plan.model_copy(update={"sheet_category": sheet_category(sheet.name)})
        outcome = parse_table(sheet, plan, context.default_year)
        done = await repaired(
            self._extractor, sheet, context, (outcome.rows, outcome.quarantine), plan
        )
        return SheetResult(
            sheet=sheet.name,
            kind=SheetKind.TABLE,
            rows=done.rows,
            quarantine=done.quarantine,
            used_llm=done.used_llm or bool(mapping is not None and mapping.source == "llm"),
            cache_hit=done.cache_hit or bool(mapping is not None and mapping.source == "cache"),
        )


def _text_context(context: SupplierContext) -> TextContext:
    lowered = context.filename.casefold()
    if any(word in lowered for word in PREORDER_WORDS):
        return TextContext(
            default_year=context.default_year,
            price_type=PriceType.PREORDER,
            availability=Availability.PREORDER,
        )
    return TextContext(default_year=context.default_year)


def year_of(filename: str, fallback: int) -> int:
    """The year a file's undated prices refer to: one printed in its name, else this year."""
    match = YEAR_IN_NAME.search(filename)
    if match is not None:
        return int(match.group("year"))
    short = SHORT_DATE.search(filename)
    return 2000 + int(short.group("year")) if short is not None else fallback


def failed_sheet(sheet: RawSheet, kind: SheetKind, code: str = "sheet_failed") -> SheetResult:
    """Every filled row of a sheet in quarantine under one code."""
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


__all__ = ["FileResult", "PriceIntakePipeline", "year_of"]
