"""The orchestrator: analyze every sheet with the model, apply its plan, fall back to code.

Each sheet is first given to the model, which maps its layout and fields to the canonical
product/offer schema. The plan is validated and applied by the deterministic parser; rows
it cannot read go back to the model with their context. A model outage or an invalid plan
falls back to the code's own routing and parsers. One broken sheet never fails the file.
"""

import asyncio
import re
from datetime import UTC, date, datetime
from pathlib import PurePath
from typing import Final

import structlog

from gorbusha.features.catalog.application.price_intake.block_reading import read_blocks
from gorbusha.features.catalog.application.price_intake.file_result import FileResult
from gorbusha.features.catalog.application.price_intake.repair import repaired
from gorbusha.features.catalog.domain.price_intake.blocks import BlockContext, parse_blocks
from gorbusha.features.catalog.domain.price_intake.blocks_plan import PlannedBlockContext
from gorbusha.features.catalog.domain.price_intake.brands import sheet_brand, sheet_category
from gorbusha.features.catalog.domain.price_intake.columns import heuristic_plan, parse_table
from gorbusha.features.catalog.domain.price_intake.enums import Availability, PriceType, SheetKind
from gorbusha.features.catalog.domain.price_intake.headers import ColumnPlan
from gorbusha.features.catalog.domain.price_intake.inline import TextContext, parse_text_sheet
from gorbusha.features.catalog.domain.price_intake.models import QuarantineEntry, SheetResult
from gorbusha.features.catalog.domain.price_intake.ports import (
    ExportReader,
    SheetMapper,
    SupplierContext,
    TextExtractor,
    WorkbookReader,
)
from gorbusha.features.catalog.domain.price_intake.price_meaning import with_stated_price
from gorbusha.features.catalog.domain.price_intake.routing import classify_sheet
from gorbusha.features.catalog.domain.price_intake.sheet_plan import SheetPlan
from gorbusha.features.catalog.domain.price_intake.sheets import RawSheet, WorkbookData

log = structlog.stdlib.get_logger(__name__)
PREORDER_WORDS: Final = ("предзаказ", "preorder", "pre-order")
YEAR_IN_NAME: Final = re.compile(r"(?<!\d)(?P<year>20\d{2})(?!\d)")
SHORT_DATE: Final = re.compile(r"\b\d{1,2}\.\d{1,2}\.(?P<year>\d{2})\b")


class PriceIntakePipeline:
    """Reads any price list; the model analyzes every sheet, the code applies the plan."""

    def __init__(
        self,
        reader: WorkbookReader,
        mapper: SheetMapper | None = None,
        extractor: TextExtractor | None = None,
        *,
        exports: ExportReader | None = None,
        today: date | None = None,
    ) -> None:
        self._reader = reader
        self._exports = exports
        self._mapper = mapper
        self._extractor = extractor
        self._today = today or datetime.now(UTC).date()

    async def parse_bytes(self, filename: str, data: bytes) -> FileResult:
        """Parse an uploaded file held in memory; `WorkbookReadError` for an unreadable one."""
        if self._exports is not None:
            exported = await asyncio.to_thread(self._exports.read, data)
            if exported is not None:
                result = FileResult(filename=filename, sheets=(exported,))
                log.info("Выгрузка 1С разобрана", **result.summary())
                return result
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
        heuristic = heuristic_plan(sheet)
        plan: SheetPlan | None = None
        source = "heuristic"
        if self._mapper is not None:
            try:
                mapping = await self._mapper.plan_for(sheet, heuristic, context)
                plan, source = mapping.plan, mapping.source
                if plan is not None:
                    plan = with_stated_price(plan, sheet, context.filename)
            except Exception as error:  # сбой модели не роняет лист
                log.exception(
                    "Модель не разобрала лист прайса",
                    sheet=sheet.name,
                    error_type=type(error).__name__,
                )
        try:
            if plan is not None:
                planned = await self._planned(sheet, context, plan, source)
                if planned is not None:
                    return planned
            return await self._deterministic(sheet, context, kind, heuristic)
        except Exception as error:  # одна сломанная страница не роняет файл
            log.exception(
                "Лист прайса не разобран, строки отправлены в карантин",
                sheet=sheet.name,
                error_type=type(error).__name__,
            )
            return failed_sheet(sheet, kind)

    async def _planned(
        self, sheet: RawSheet, context: SupplierContext, plan: SheetPlan, source: str
    ) -> SheetResult | None:
        if not plan.is_valid_for(sheet.width):
            return None
        if plan.sheet_category is None:
            plan = plan.model_copy(update={"sheet_category": sheet_category(sheet.name)})
        if plan.layout is SheetKind.TABLE:
            if plan.header_row is None or plan.header_row >= len(sheet.rows):
                return None
            table = plan.to_column_plan()
            if table is None:
                return None
            table_outcome = parse_table(sheet, table, context.default_year)
            done = await repaired(
                self._extractor,
                sheet,
                context,
                (table_outcome.rows, table_outcome.quarantine),
                table,
            )
            return SheetResult(
                sheet=sheet.name,
                kind=SheetKind.TABLE,
                rows=done.rows,
                quarantine=done.quarantine,
                used_llm=done.used_llm or source == "llm",
                cache_hit=done.cache_hit or source == "cache",
            )
        if plan.layout is SheetKind.BLOCKS:
            text_context = _text_context(context)
            block_context = PlannedBlockContext(
                default_year=context.default_year,
                price_type=text_context.price_type,
                availability=text_context.availability,
                sheet_brand=sheet_brand(sheet.name),
            )
            block_outcome = read_blocks(sheet, plan, block_context)
            done = await repaired(
                self._extractor,
                sheet,
                context,
                (block_outcome.rows, block_outcome.quarantine),
            )
            return SheetResult(
                sheet=sheet.name,
                kind=SheetKind.BLOCKS,
                rows=done.rows,
                quarantine=done.quarantine,
                used_llm=done.used_llm or source == "llm",
                cache_hit=done.cache_hit or source == "cache",
            )
        return await self._free_text(sheet, context, source=source)

    async def _deterministic(
        self,
        sheet: RawSheet,
        context: SupplierContext,
        kind: SheetKind,
        heuristic: ColumnPlan | None,
    ) -> SheetResult:
        if kind is SheetKind.TABLE:
            if heuristic is None:
                return await self._free_text(sheet, context, code="no_column_mapping")
            plan = heuristic
            if plan.sheet_category is None:
                plan = plan.model_copy(update={"sheet_category": sheet_category(sheet.name)})
            table_outcome = parse_table(sheet, plan, context.default_year)
            done = await repaired(
                self._extractor,
                sheet,
                context,
                (table_outcome.rows, table_outcome.quarantine),
                plan,
            )
            return SheetResult(
                sheet=sheet.name,
                kind=SheetKind.TABLE,
                rows=done.rows,
                quarantine=done.quarantine,
                used_llm=done.used_llm,
                cache_hit=done.cache_hit,
            )
        if kind is SheetKind.BLOCKS:
            text_context = _text_context(context)
            block_context = BlockContext(
                default_year=context.default_year,
                price_type=text_context.price_type,
                availability=text_context.availability,
                sheet_brand=sheet_brand(sheet.name),
            )
            block_outcome = parse_blocks(sheet, block_context)
            done = await repaired(
                self._extractor,
                sheet,
                context,
                (block_outcome.rows, block_outcome.quarantine),
            )
            return SheetResult(
                sheet=sheet.name,
                kind=SheetKind.BLOCKS,
                rows=done.rows,
                quarantine=done.quarantine,
                used_llm=done.used_llm,
                cache_hit=done.cache_hit,
            )
        return await self._free_text(sheet, context)

    async def _free_text(
        self,
        sheet: RawSheet,
        context: SupplierContext,
        code: str | None = None,
        source: str = "heuristic",
    ) -> SheetResult:
        """A sheet read line by line: by the model when there is one, else by the code."""
        if self._extractor is not None:
            read = await self._extractor.extract(sheet, context)
            return SheetResult(
                sheet=sheet.name,
                kind=SheetKind.TEXT,
                rows=read.rows,
                quarantine=read.quarantine,
                used_llm=read.used_llm or source == "llm",
                cache_hit=read.cache_hit or source == "cache",
            )
        if code is not None:
            return failed_sheet(sheet, SheetKind.TABLE, code)
        fallback = parse_text_sheet(sheet, _text_context(context))
        return SheetResult(
            sheet=sheet.name,
            kind=SheetKind.TEXT,
            rows=fallback.rows,
            quarantine=fallback.quarantine,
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
