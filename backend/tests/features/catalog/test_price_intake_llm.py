"""The model adapter, its structured-output fallbacks and the text-extraction cache."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import SecretStr

from gorbusha.features.catalog.application.price_intake.contracts import SupplierContext
from gorbusha.features.catalog.domain.price_intake.enums import Availability
from gorbusha.features.catalog.domain.price_intake.sheets import RawSheet
from gorbusha.features.catalog.infrastructure.price_intake.cache import JsonFileCache
from gorbusha.features.catalog.infrastructure.price_intake.llm import (
    OpenRouterClient,
    StructuredLlmError,
)
from gorbusha.features.catalog.infrastructure.price_intake.settings import PriceParserSettings
from gorbusha.features.catalog.infrastructure.price_intake.text import LlmTextExtractor


def _settings(models: str = "deepseek/deepseek-v4-flash") -> PriceParserSettings:
    return PriceParserSettings(
        api_key=SecretStr("test-key"),
        models=models,
        max_retries=0,
        cache_dir=Path(".cache/test"),
    )


def _answer(content: str) -> httpx.Response:
    return httpx.Response(
        200,
        json={"choices": [{"message": {"content": content}, "finish_reason": "stop"}]},
    )


def _client(
    handler: Callable[[httpx.Request], httpx.Response],
    settings: PriceParserSettings | None = None,
) -> tuple[OpenRouterClient, httpx.AsyncClient]:
    settings = settings or _settings()
    transport = httpx.MockTransport(handler)
    http = httpx.AsyncClient(
        transport=transport,
        base_url=settings.base_url.rstrip("/") + "/",
    )
    return OpenRouterClient(settings, http), http


async def test_structured_call_returns_json_object() -> None:
    client, http = _client(lambda request: _answer('{"answer": "ok"}'))
    try:
        result = await client.complete_json(
            schema_name="probe",
            schema={"type": "object"},
            system="system",
            user="user",
            max_tokens=10,
        )
    finally:
        await http.aclose()
    assert result == {"answer": "ok"}


async def test_json_schema_falls_back_to_json_object() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = request.content.decode()
        calls.append(body)
        if '"json_schema"' in body:
            return httpx.Response(400, json={"error": "unsupported"})
        return _answer('{"answer": "fallback"}')

    client, http = _client(handler)
    try:
        result = await client.complete_json(
            schema_name="probe",
            schema={"type": "object"},
            system="system",
            user="user",
            max_tokens=10,
        )
    finally:
        await http.aclose()
    assert result == {"answer": "fallback"}
    assert len(calls) == 2
    assert '"json_schema"' in calls[0]
    assert '"json_object"' in calls[1]


async def test_model_fallback_after_an_invalid_answer() -> None:
    attempts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = request.content.decode()
        attempts.append(body)
        if "bad/model" in body:
            return _answer("not json")
        return _answer('{"answer": "second"}')

    client, http = _client(handler, _settings("bad/model,deepseek/deepseek-v4-flash"))
    try:
        result = await client.complete_json(
            schema_name="probe",
            schema={"type": "object"},
            system="system",
            user="user",
            max_tokens=10,
        )
    finally:
        await http.aclose()
    assert result == {"answer": "second"}
    assert len(attempts) == 2


async def test_deepseek_reasoning_is_disabled_but_glm_keeps_it() -> None:
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return _answer('{"answer": "ok"}')

    deepseek, deepseek_http = _client(handler)
    try:
        await deepseek.complete_json(
            schema_name="probe",
            schema={"type": "object"},
            system="system",
            user="user",
            max_tokens=10,
        )
    finally:
        await deepseek_http.aclose()
    glm, glm_http = _client(handler, _settings("z-ai/glm-5.3-flash"))
    try:
        await glm.complete_json(
            schema_name="probe",
            schema={"type": "object"},
            system="system",
            user="user",
            max_tokens=10,
        )
    finally:
        await glm_http.aclose()
    assert bodies[0]["reasoning"] == {"enabled": False}
    assert bodies[1]["reasoning"] == {"enabled": True, "effort": "minimal"}


async def test_key_is_read_from_the_openrouter_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "present")
    settings = PriceParserSettings()
    assert settings.has_key


class _ExtractorClient:
    """A model that returns one known offer for one known line."""

    def __init__(self) -> None:
        self.calls = 0
        self.fail = False

    async def complete_json(
        self,
        *,
        schema_name: str,
        schema: dict[str, Any],
        system: str,
        user: str,
        max_tokens: int,
    ) -> dict[str, Any]:
        self.calls += 1
        if self.fail:
            raise StructuredLlmError("provider_unavailable", 503)
        return {
            "items": [
                {
                    "row": 1,
                    "name": "iPhone 15",
                    "brand": "Apple",
                    "ram_gb": None,
                    "storage_gb": None,
                    "color": None,
                    "sku": None,
                    "price": "51700",
                    "currency": "RUB",
                    "region": "IN",
                    "stock_qty": None,
                    "availability": "in_stock",
                    "delivery_date": None,
                }
            ]
        }

    async def aclose(self) -> None:
        return None


def _stock_sheet() -> RawSheet:
    return RawSheet("Лист1", (("15 128GB Black 🇮🇳 51 700",),))


async def test_text_extraction_fills_storage_from_the_line_and_caches(tmp_path: Path) -> None:
    client = _ExtractorClient()
    settings = PriceParserSettings(cache_dir=tmp_path, batch_size=10)
    extractor = LlmTextExtractor(client, JsonFileCache(tmp_path), settings)
    context = SupplierContext("stock.xlsx", "supplier", 2026)
    first = await extractor.extract(_stock_sheet(), context)
    second = await extractor.extract(_stock_sheet(), context)
    assert len(first.rows) == 1
    row = first.rows[0]
    assert (row.model, row.storage_gb, row.color, row.region) == (
        "iPhone 15",
        128,
        "Black",
        "IN",
    )
    assert (row.availability, first.used_llm) == (Availability.IN_STOCK, True)
    assert second.cache_hit
    assert not second.used_llm
    assert client.calls == 1


async def test_text_extraction_falls_back_when_the_model_is_down(tmp_path: Path) -> None:
    client = _ExtractorClient()
    client.fail = True
    settings = PriceParserSettings(cache_dir=tmp_path, batch_size=10)
    extractor = LlmTextExtractor(client, JsonFileCache(tmp_path), settings)
    outcome = await extractor.extract(
        _stock_sheet(), SupplierContext("stock.xlsx", "supplier", 2026)
    )
    assert len(outcome.rows) == 1
    assert outcome.rows[0].storage_gb == 128
    assert not outcome.used_llm
