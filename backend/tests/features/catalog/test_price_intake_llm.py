"""The intake's model calls: through the platform's port, cached, bounded, checked."""

import json
from datetime import timedelta
from decimal import Decimal
from typing import Any, cast

import pytest

from gorbusha.core.ai.calls import CallContext, ModelRef, ModelRoute, PlatformAccount, Provider
from gorbusha.core.ai.errors import AiCallError, AiFailure
from gorbusha.core.ai.port import AiProviders
from gorbusha.core.ai.requests import ChatRequest
from gorbusha.core.ai.results import ChatResult, Usage
from gorbusha.features.catalog.application.price_intake.contracts import SupplierContext
from gorbusha.features.catalog.application.price_intake.repair import repaired
from gorbusha.features.catalog.domain.price_intake.columns import heuristic_plan, parse_table
from gorbusha.features.catalog.domain.price_intake.enums import PriceType
from gorbusha.features.catalog.domain.price_intake.sheets import RawSheet
from gorbusha.features.catalog.infrastructure.price_intake.build import fallback_route
from gorbusha.features.catalog.infrastructure.price_intake.cache import IntakeCache
from gorbusha.features.catalog.infrastructure.price_intake.llm import (
    FEATURE,
    CallLimits,
    PlatformModelClient,
    StructuredLlmError,
)
from gorbusha.features.catalog.infrastructure.price_intake.settings import PriceParserSettings
from gorbusha.features.catalog.infrastructure.price_intake.text import LlmTextExtractor
from tests.features.catalog.test_price_intake_pipeline import MemoryCache

ROUTE = ModelRoute(ModelRef(Provider.OPENROUTER, "deepseek/deepseek-v4-flash"))
CONTEXT = SupplierContext("price.xlsx", "price", 2026)


class Port:
    """The model port: records what it was asked and answers one text."""

    def __init__(self, text: str = "{}", failure: AiFailure | None = None) -> None:
        self.text = text
        self.failure = failure
        self.calls: list[tuple[CallContext, ChatRequest]] = []

    async def chat(
        self, context: CallContext, route: ModelRoute, request: ChatRequest
    ) -> ChatResult:
        self.calls.append((context, request))
        if self.failure is not None:
            raise AiCallError(self.failure)
        return ChatResult(self.text, (), "stop", route.primary, Usage(10, 0, 10))


async def _route() -> ModelRoute | None:
    return ROUTE


def _client(port: Port) -> PlatformModelClient:
    return PlatformModelClient(
        cast("AiProviders", port), _route, CallLimits(timedelta(seconds=30), 4096)
    )


async def test_a_call_is_metered_zero_retention_and_strict() -> None:
    port = Port('```json\n{"items": []}\n```')
    answer = await _client(port).complete_json(
        schema_name="price_line_extraction", schema={"type": "object"}, system="S", user="U",
        max_tokens=9000,
    )  # fmt: skip
    assert answer == {"items": []}
    context, request = port.calls[0]
    assert (context.feature, context.platform_account) == (FEATURE, PlatformAccount.PRICE_IMPORT)
    assert request.zero_retention
    assert request.response_schema is not None
    assert request.response_schema.name == "price_line_extraction"
    assert (request.temperature, request.max_output_tokens) == (0.0, 4096)


async def test_a_failed_call_is_a_coded_error() -> None:
    port = Port(failure=AiFailure.MODEL_UNAVAILABLE)
    with pytest.raises(StructuredLlmError) as raised:
        await _client(port).complete_json(
            schema_name="x", schema={}, system="S", user="U", max_tokens=10
        )
    assert raised.value.code == AiFailure.MODEL_UNAVAILABLE.value


def test_the_settings_route_names_the_fallbacks() -> None:
    route = fallback_route(("deepseek/deepseek-v4-flash", "z-ai/glm-5.3-flash"))
    assert route is not None
    assert route.primary.model == "deepseek/deepseek-v4-flash"
    assert [model.model for model in route.fallbacks] == ["z-ai/glm-5.3-flash"]
    assert fallback_route(()) is None


class Lines:
    """A model that reads every line it is shown as one offer, and counts its calls."""

    def __init__(self, prices: dict[int, int]) -> None:
        self.prices = prices
        self.calls = 0
        self.shown: list[list[int]] = []

    async def complete_json(
        self,
        *,
        schema_name: str,
        schema: dict[str, Any],
        system: str,
        user: str,
        max_tokens: int,
    ) -> dict[str, Any]:
        del schema_name, schema, system, max_tokens
        self.calls += 1
        lines = json.loads(user.split("Lines:\n", 1)[1].split("\n\n", 1)[0])
        self.shown.append([line["row"] for line in lines])
        return {
            "items": [
                {
                    "row": line["row"],
                    "name": "iPhone 16 Pro 256GB Desert",
                    "brand": "Apple",
                    "sku": None,
                    "prices": [
                        {
                            "amount": self.prices[line["row"]],
                            "price_type": "base",
                            "currency": "RUB",
                        }
                    ],
                    "region": "IN" if line["row"] == 2 else "US",
                    "stock_qty": None,
                    "availability": "in_stock",
                    "delivery_date": None,
                    "storage_gb": None,
                    "ram_gb": None,
                    "color": None,
                    "category": None,
                }
                for line in lines
                if line["row"] in self.prices
            ]
        }


def _extractor(model: Lines, settings: PriceParserSettings | None = None) -> LlmTextExtractor:
    return LlmTextExtractor(model, IntakeCache(MemoryCache()), settings or PriceParserSettings())


async def test_flag_lines_are_read_with_the_product_above_them() -> None:
    sheet = RawSheet("Apple", (("16 Pro 256 Desert",), ("🇮🇳 104500",), ("🇺🇸 101000",)))
    model = Lines({2: 104500, 3: 101000})
    outcome = await _extractor(model).extract(sheet, CONTEXT)
    assert sorted((row.region, row.price) for row in outcome.rows) == [
        ("IN", Decimal(104500)),
        ("US", Decimal(101000)),
    ]
    assert outcome.used_llm


async def test_a_second_read_of_the_same_lines_is_cached() -> None:
    model = Lines({1: 69990})
    extractor = _extractor(model)
    lines = ((1, "iPhone 16 Pro 256GB 69 990"),)
    first = await extractor.read_lines("Лист", lines, CONTEXT)
    second = await extractor.read_lines("Лист", lines, CONTEXT)
    assert (len(first.rows), len(second.rows), model.calls) == (1, 1, 1)
    assert second.cache_hit


async def test_context_lines_are_shown_but_not_read() -> None:
    model = Lines({3: 101000, 1: 1})
    lines = ((1, "16 Pro 256 Desert"), (2, "note"), (3, "🇺🇸 101000"))
    outcome = await _extractor(model).read_lines("Лист", lines, CONTEXT, frozenset({3}))
    assert model.shown == [[1, 2, 3]]
    assert [row.raw_payload["source_row"] for row in outcome.rows] == [3]


async def test_the_file_budget_bounds_the_model_rows() -> None:
    model = Lines(dict.fromkeys(range(1, 11), 1000))
    lines = tuple((number, f"item {number} 1000") for number in range(1, 11))
    outcome = await _extractor(
        model, PriceParserSettings(max_model_rows=4, batch_size=5)
    ).read_lines("Лист", lines, CONTEXT)
    assert len(outcome.rows) == 4


async def test_table_rows_the_code_missed_are_read_with_their_headers() -> None:
    sheet = RawSheet(
        "Прайс",
        (
            ("Наименование", "Цена", "Остаток"),
            ("iPhone 16 128GB", "69 990", 2),
            ("AirPods 4", "по запросу 12990", ""),
        ),
    )
    plan = heuristic_plan(sheet)
    assert plan is not None
    outcome = parse_table(sheet, plan, 2026)
    assert [entry.row for entry in outcome.quarantine] == [3]
    model = Lines({3: 12990})
    done = await repaired(
        _extractor(model), sheet, CONTEXT, (outcome.rows, outcome.quarantine), plan
    )
    assert not done.quarantine
    assert len(done.rows) == 2
    assert model.shown == [[2, 3]]
    assert done.rows[-1].price_type is PriceType.BASE


async def test_a_line_with_two_prices_gives_both() -> None:
    class TwoPrices:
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
            price = {"price_type": "purchase", "currency": "RUB", "amount": 45000}
            retail = {"price_type": "retail", "currency": "RUB", "amount": "bad"}
            return {"items": [{"row": 1, "name": "Dyson V15", "prices": [price, retail,
                    {"price_type": "retail", "currency": "rub", "amount": 59990}]}]}  # fmt: skip

    extractor = LlmTextExtractor(TwoPrices(), IntakeCache(None), PriceParserSettings())
    outcome = await extractor.read_lines("Лист", ((1, "Dyson V15 45000 59990"),), CONTEXT)
    assert sorted((row.price_type.value, row.price) for row in outcome.rows) == [
        ("purchase", Decimal(45000)),
        ("retail", Decimal(59990)),
    ]
