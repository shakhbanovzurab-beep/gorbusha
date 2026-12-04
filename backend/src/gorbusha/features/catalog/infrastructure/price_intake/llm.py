"""An OpenAI-compatible structured-output client, OpenRouter by default.

The rest of the pipeline sees only `StructuredLlmClient`, so another OpenAI-compatible
provider is a settings change, not a code change.
"""

import asyncio
import json
from dataclasses import dataclass, replace
from typing import Any, Protocol

import httpx
import structlog

from gorbusha.features.catalog.infrastructure.price_intake.settings import PriceParserSettings

log = structlog.stdlib.get_logger(__name__)
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
FORMAT_STATUSES = frozenset({400, 404, 422})


class StructuredLlmError(RuntimeError):
    """A model call failed with a closed reason code."""

    def __init__(self, code: str, status: int | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.status = status


@dataclass(frozen=True, slots=True)
class _Call:
    """One structured request, before and after the response-format fallback."""

    model: str
    schema_name: str
    schema: dict[str, Any]
    system: str
    user: str
    max_tokens: int
    structured: bool = True


class StructuredLlmClient(Protocol):
    """The only model-facing port of the intake."""

    async def complete_json(
        self,
        *,
        schema_name: str,
        schema: dict[str, Any],
        system: str,
        user: str,
        max_tokens: int,
    ) -> dict[str, Any]: ...

    async def aclose(self) -> None: ...


class OpenRouterClient:
    """OpenRouter's chat completions with JSON Schema and model fallbacks."""

    def __init__(
        self, settings: PriceParserSettings, client: httpx.AsyncClient | None = None
    ) -> None:
        key = settings.api_key.get_secret_value() if settings.api_key is not None else ""
        self._models = settings.model_list
        self._retries = settings.max_retries
        self._max_tokens = settings.max_output_tokens
        self._reasoning = settings.reasoning_enabled
        self._client = client or httpx.AsyncClient(
            base_url=settings.base_url.rstrip("/") + "/",
            headers={
                "Authorization": f"Bearer {key}",
                "X-Title": "Gorbusha price intake",
                "Content-Type": "application/json",
            },
            timeout=httpx.Timeout(settings.timeout_seconds),
        )

    async def complete_json(
        self,
        *,
        schema_name: str,
        schema: dict[str, Any],
        system: str,
        user: str,
        max_tokens: int,
    ) -> dict[str, Any]:
        """Ask the first working model for one JSON object matching the schema."""
        if not self._models:
            raise StructuredLlmError("no_model_configured")
        failure = StructuredLlmError("no_model_configured")
        template = _Call(
            model="",
            schema_name=schema_name,
            schema=schema,
            system=system,
            user=user,
            max_tokens=max_tokens,
        )
        for model in self._models:
            try:
                return await self._with_fallback(replace(template, model=model))
            except StructuredLlmError as error:
                failure = error
                log.warning(
                    "Модель прайс-парсера не ответила",
                    model=model,
                    code=error.code,
                    status=error.status,
                )
        raise failure

    async def aclose(self) -> None:
        """Close the HTTP pool owned by this client."""
        await self._client.aclose()

    async def _with_fallback(self, call: _Call) -> dict[str, Any]:
        try:
            return await self._request(replace(call, structured=True))
        except StructuredLlmError as error:
            if error.code != "response_format_unsupported":
                raise
        return await self._request(replace(call, structured=False))

    async def _request(self, call: _Call) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": call.model,
            "messages": [
                {"role": "system", "content": call.system},
                {"role": "user", "content": call.user},
            ],
            "temperature": 0,
            "max_tokens": min(call.max_tokens, self._max_tokens),
            "reasoning": _reasoning_for(call.model, enabled=self._reasoning),
            "response_format": _response_format(
                call.schema_name, call.schema, structured=call.structured
            ),
        }
        for attempt in range(self._retries + 1):
            try:
                response = await self._client.post("chat/completions", json=body)
            except httpx.HTTPError as error:
                if attempt < self._retries:
                    await asyncio.sleep(0.5 * (attempt + 1))
                    continue
                raise StructuredLlmError("transport_error") from error
            if response.status_code == httpx.codes.OK:
                try:
                    answer = response.json()
                except ValueError as error:
                    raise StructuredLlmError("invalid_envelope", response.status_code) from error
                return _content_of(answer)
            code = _error_code(response.status_code, structured=call.structured)
            if response.status_code in RETRY_STATUSES and attempt < self._retries:
                await asyncio.sleep(0.5 * (attempt + 1))
                continue
            raise StructuredLlmError(code, response.status_code)
        raise StructuredLlmError("retry_exhausted")


def _reasoning_for(model: str, *, enabled: bool) -> dict[str, Any]:
    """DeepSeek can switch reasoning off; GLM and MiniMax reject an explicit disable."""
    if enabled or not model.startswith("deepseek/"):
        return {"enabled": True, "effort": "minimal"}
    return {"enabled": False}


def _response_format(name: str, schema: dict[str, Any], *, structured: bool) -> dict[str, Any]:
    if not structured:
        return {"type": "json_object"}
    return {
        "type": "json_schema",
        "json_schema": {"name": name, "strict": True, "schema": schema},
    }


def _error_code(status: int, *, structured: bool) -> str:
    if status in FORMAT_STATUSES:
        return "response_format_unsupported" if structured else "bad_request"
    if status in {401, 403}:
        return "auth_failed"
    if status == 429:
        return "rate_limited"
    if status >= 500:
        return "provider_unavailable"
    return "request_failed"


def _content_of(answer: dict[str, Any]) -> dict[str, Any]:
    try:
        content = answer["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as error:
        raise StructuredLlmError("invalid_envelope") from error
    text = _text_of(content).strip()
    if text.startswith("```"):
        text = text.removeprefix("```json").removeprefix("```")
        text = text[: text.rfind("```")] if "```" in text else text
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise StructuredLlmError("invalid_json")
    try:
        parsed = json.loads(text[start : end + 1])
    except ValueError as error:
        raise StructuredLlmError("invalid_json") from error
    if not isinstance(parsed, dict):
        raise StructuredLlmError("invalid_json_object")
    return parsed


def _text_of(content: object) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    return ""
