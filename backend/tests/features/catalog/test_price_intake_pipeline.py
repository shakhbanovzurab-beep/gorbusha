"""The full pipeline over the real example files, the model's second pass and its cache."""

from collections.abc import Sequence
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from gorbusha.core.cache.port import CacheKey
from gorbusha.core.documents.extraction import DocumentReader
from gorbusha.features.catalog.application.price_intake.contracts import (
    MappingOutcome,
    SupplierContext,
    TextOutcome,
)
from gorbusha.features.catalog.application.price_intake.pipeline import (
    PriceIntakePipeline,
    year_of,
)
from gorbusha.features.catalog.domain.price_intake.columns import ColumnPlan, heuristic_plan
from gorbusha.features.catalog.domain.price_intake.fingerprint import structure_fingerprint
from gorbusha.features.catalog.domain.price_intake.inline import TextContext, parse_text_sheet
from gorbusha.features.catalog.domain.price_intake.models import CanonicalRow
from gorbusha.features.catalog.domain.price_intake.sheet_plan import SheetPlan
from gorbusha.features.catalog.domain.price_intake.sheets import RawSheet, WorkbookData
from gorbusha.features.catalog.infrastructure.price_intake.cache import IntakeCache
from gorbusha.features.catalog.infrastructure.price_intake.files import PriceFileReader
from gorbusha.features.catalog.infrastructure.price_intake.mapping import LlmSheetMapper
from gorbusha.features.catalog.infrastructure.price_intake.workbook import read_spreadsheet

PRICES = Path(__file__).resolve().parents[4] / "prices"


class FakeMapper:
    """Returns the deterministic plan and counts calls."""

    def __init__(self) -> None:
        self.calls = 0

    async def plan_for(
        self, sheet: RawSheet, heuristic: ColumnPlan | None, context: SupplierContext
    ) -> MappingOutcome:
        self.calls += 1
        plan = None if heuristic is None else SheetPlan.from_column_plan(heuristic)
        return MappingOutcome(plan, "heuristic")


class FakeExtractor:
    """Reads free text with the code, as a deployment without a model does."""

    async def extract(self, sheet: RawSheet, context: SupplierContext) -> TextOutcome:
        outcome = parse_text_sheet(sheet, TextContext(context.default_year))
        return TextOutcome(outcome.rows, outcome.quarantine)

    async def read_lines(
        self,
        sheet: str,
        lines: tuple[tuple[int, str], ...],
        context: SupplierContext,
        own: frozenset[int] | None = None,
    ) -> TextOutcome:
        return TextOutcome()


def _files() -> list[Path]:
    if not PRICES.is_dir() or not any(PRICES.glob("*")):
        pytest.skip("example workbooks are absent")
    return sorted(PRICES.glob("*"))


def _pipeline() -> PriceIntakePipeline:
    return PriceIntakePipeline(PriceFileReader(DocumentReader()), FakeMapper(), FakeExtractor())


async def test_every_file_parses_and_rejects_only_broken_rows() -> None:
    pipeline = _pipeline()
    summaries = {}
    for path in _files():
        result = await pipeline.parse_bytes(path.name, path.read_bytes())
        summaries[result.filename] = result.summary()
    price_list = _summary(summaries, "Price - List")
    assert (price_list["parsed"], price_list["quarantined"]) == (543, 0)
    preorder = _summary(summaries, "ПРЕДЗАКАЗ")
    assert (preorder["parsed"], preorder["quarantined"]) == (1149, 0)
    table = _summary(summaries, "29.11")
    # Строка раздела без цены теперь категория, а строка с одним остатком — предложение.
    assert (table["parsed"], table["quarantined"]) == (5085, 6)
    stock = _summary(summaries, "наличии")
    assert (stock["parsed"], stock["quarantined"]) == (116, 0)
    assert all(summary["fatal"] is None for summary in summaries.values())


def _summary(summaries: dict[str, dict[str, Any]], fragment: str) -> dict[str, Any]:
    return next(value for key, value in summaries.items() if fragment in key)


async def test_three_samples_from_each_file() -> None:
    pipeline = _pipeline()
    samples: dict[str, list[CanonicalRow]] = {}
    for path in _files():
        result = await pipeline.parse_bytes(path.name, path.read_bytes())
        samples[result.filename] = list(result.rows[:3])
    price_list = _sample(samples, "Price - List")[0]
    assert (price_list.brand, price_list.model, price_list.price) == (
        "Apple",
        "iPhone 15",
        Decimal("52360"),
    )
    assert price_list.delivery_date == date(2026, 11, 18)
    preorder = _sample(samples, "ПРЕДЗАКАЗ")[0]
    assert (preorder.price_type.value, preorder.availability.value) == ("preorder", "preorder")
    table = _sample(samples, "29.11")[0]
    assert (table.brand, table.model, table.storage_gb) == ("Apple", "iPhone 17 Pro", 512)
    stock = _sample(samples, "наличии")[0]
    assert (stock.model, stock.storage_gb, stock.color, stock.price) == (
        "iPhone 14",
        512,
        "Blue",
        Decimal("54850"),
    )


def _sample(samples: dict[str, list[CanonicalRow]], fragment: str) -> list[CanonicalRow]:
    return next(value for key, value in samples.items() if fragment in key)


def test_fingerprint_survives_price_changes() -> None:
    header = ("Наименование", "Цена")
    first = RawSheet("Sheet", (header, ("iPhone 15 128GB", 52000), ("iPhone 16", 61000)))
    second = RawSheet("Sheet", (header, ("iPhone 15 128GB", 53000), ("iPhone 16", 62000)))
    assert structure_fingerprint(first) == structure_fingerprint(second)


def test_fingerprint_changes_when_columns_change() -> None:
    first = RawSheet("Sheet", (("Наименование", "Цена"), ("iPhone 15", 52000)))
    second = RawSheet("Sheet", (("Наименование", "Цена", "Склад"), ("iPhone 15", 52000, 1)))
    assert structure_fingerprint(first) != structure_fingerprint(second)


def test_the_year_comes_from_the_file_name() -> None:
    assert year_of("Прайс 2027.xlsx", 2026) == 2027
    assert year_of("Price - List 16.11.25.xlsx", 2026) == 2025
    assert year_of("price.xlsx", 2026) == 2026


class MemoryCache:
    """The LRU cache as a dictionary."""

    def __init__(self) -> None:
        self.values: dict[str, bytes] = {}

    async def get(self, key: CacheKey) -> bytes | None:
        return self.values.get(key.render())

    async def get_many(self, keys: Sequence[CacheKey]) -> list[bytes | None]:
        return [self.values.get(key.render()) for key in keys]

    async def set(self, key: CacheKey, value: bytes, ttl: timedelta) -> None:
        del ttl
        self.values[key.render()] = value

    async def delete(self, *keys: CacheKey) -> None:
        for key in keys:
            self.values.pop(key.render(), None)


class PlanClient:
    """A model that answers one fixed column plan."""

    def __init__(self, plan: dict[str, Any]) -> None:
        self.plan = plan
        self.calls = 0

    async def complete_json(
        self,
        *,
        schema_name: str,
        schema: dict[str, Any],
        system: str,
        user: str,
        max_tokens: int,
    ) -> dict[str, Any]:
        del schema_name, schema, system, user, max_tokens
        self.calls += 1
        return self.plan


async def test_column_mapping_is_cached_by_structure() -> None:
    path = next(PRICES.glob("*.xls"), None)
    if path is None:
        pytest.skip("example workbook is absent")
    workbook = WorkbookData(path.name, read_spreadsheet(path.read_bytes()))
    sheet = workbook.sheets[0]
    heuristic = heuristic_plan(sheet)
    assert heuristic is not None
    client = PlanClient(heuristic.model_dump(mode="json"))
    mapper = LlmSheetMapper(client, IntakeCache(MemoryCache()))
    context = SupplierContext(workbook.filename, "supplier", 2026)
    first = await mapper.plan_for(sheet, heuristic, context)
    second = await mapper.plan_for(sheet, heuristic, context)
    assert (first.source, second.source, client.calls) == ("llm", "cache", 1)
    assert first.plan is not None
    assert first.plan.to_column_plan() == heuristic


async def test_the_model_plan_wins_where_it_reads_more_rows() -> None:
    sheet = RawSheet(
        "Прайс",
        (
            ("Позиция товара", "Склад Москва", "Сколько стоит"),
            ("iPhone 16 128GB", 3, 69990),
            ("AirPods 4", 5, 12990),
        ),
    )
    answer = {
        "header_row": 0,
        "columns": {"name": 0, "stock": 1},
        "price_columns": [{"column": 2, "price_type": "purchase", "currency": None}],
        "sheet_brand": None,
        "sheet_category": None,
        "default_currency": "RUB",
    }
    mapper = LlmSheetMapper(PlanClient(answer), IntakeCache(None))
    outcome = await mapper.plan_for(sheet, None, SupplierContext("p.xlsx", "p", 2026))
    assert outcome.plan is not None
    assert outcome.plan.price_columns[0].column == 2
    assert outcome.plan.columns["stock"] == 1
