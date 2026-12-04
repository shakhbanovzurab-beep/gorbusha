"""Composition of the price-intake pipeline for workers and operator scripts."""

from datetime import date
from pathlib import Path

from gorbusha.features.catalog.application.price_intake.pipeline import PriceIntakePipeline
from gorbusha.features.catalog.infrastructure.price_intake.cache import JsonFileCache
from gorbusha.features.catalog.infrastructure.price_intake.llm import OpenRouterClient
from gorbusha.features.catalog.infrastructure.price_intake.mapping import LlmSheetMapper
from gorbusha.features.catalog.infrastructure.price_intake.settings import PriceParserSettings
from gorbusha.features.catalog.infrastructure.price_intake.text import LlmTextExtractor
from gorbusha.features.catalog.infrastructure.price_intake.workbook import (
    CalamineWorkbookReader,
)


def build_price_intake(
    settings: PriceParserSettings | None = None,
    *,
    reader: CalamineWorkbookReader | None = None,
    today: date | None = None,
) -> PriceIntakePipeline:
    """Build the pipeline; without a key or with LLM disabled it stays deterministic."""
    resolved = settings or PriceParserSettings()
    workbook_reader = reader or CalamineWorkbookReader()
    if not resolved.llm_enabled or not resolved.has_key:
        return PriceIntakePipeline(workbook_reader, today=today)
    client = OpenRouterClient(resolved)
    cache = JsonFileCache(Path(resolved.cache_dir))
    return PriceIntakePipeline(
        workbook_reader,
        LlmSheetMapper(client, cache),
        LlmTextExtractor(client, cache, resolved),
        today=today,
    )
