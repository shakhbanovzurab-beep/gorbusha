"""The price intake's model calls through the platform's model port (ADR 0034).

Every call goes through `CoreServices.ai`: it is metered under the feature
`catalog.price_import`, paid by the platform account `price_import` within its own ceilings,
sent only to zero-retention endpoints that keep the strict JSON schema of the answer, and
routed to the model the operator set for the `price_import` role on Admin > AI models, with
its fallbacks. The model's answer is data: it is parsed and validated by the caller, never
trusted.
"""

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Final, Protocol

import structlog

from gorbusha.core.ai.calls import CallClass, CallContext, CallOrigin, ModelRoute, PlatformAccount
from gorbusha.core.ai.errors import AiCallError
from gorbusha.core.ai.port import AiProviders
from gorbusha.core.ai.requests import (
    ChatMessage,
    ChatRequest,
    ReasoningEffort,
    ResponseSchema,
    Role,
    TextPart,
)
from gorbusha.core.kernel.ids import new_id

log = structlog.stdlib.get_logger(__name__)
FEATURE: Final = "catalog.price_import"
type RouteSource = Callable[[], Awaitable[ModelRoute | None]]


class StructuredLlmError(RuntimeError):
    """A model call failed with a closed reason code."""

    def __init__(self, code: str, status: int | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.status = status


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


@dataclass(frozen=True, slots=True)
class CallLimits:
    """How long one call may take and how many tokens its answer may hold."""

    deadline: timedelta
    max_output_tokens: int


class PlatformModelClient:
    """Asks the price-import model for one JSON object that matches a schema."""

    def __init__(self, ai: AiProviders, routes: RouteSource, limits: CallLimits) -> None:
        self._ai = ai
        self._routes = routes
        self._limits = limits

    async def complete_json(
        self,
        *,
        schema_name: str,
        schema: dict[str, Any],
        system: str,
        user: str,
        max_tokens: int,
    ) -> dict[str, Any]:
        """The model's object; `StructuredLlmError` when no model answers with one."""
        route = await self._routes()
        if route is None:
            raise StructuredLlmError("no_model_configured")
        request = ChatRequest(
            messages=(
                ChatMessage(Role.SYSTEM, (TextPart(system),)),
                ChatMessage(Role.USER, (TextPart(user),)),
            ),
            max_output_tokens=min(max_tokens, self._limits.max_output_tokens),
            temperature=0.0,
            # Рассуждение съедало весь ответ: DeepSeek упирался в предел и отдавал пустой JSON.
            reasoning=ReasoningEffort.MINIMAL,
            response_schema=ResponseSchema(schema_name, schema),
            zero_retention=True,
        )
        context = CallContext(
            effect_key=f"{FEATURE}:{new_id()}",
            feature=FEATURE,
            call_class=CallClass.STANDARD,
            origin=CallOrigin.BACKGROUND,
            platform_account=PlatformAccount.PRICE_IMPORT,
            # Прайс-лист — коммерческие данные аккаунта, не персональные; провайдер их не хранит.
            cross_border_consent=True,
            deadline=self._limits.deadline,
        )
        try:
            result = await self._ai.chat(context, route, request)
        except AiCallError as error:
            log.warning("Модель импорта прайсов не ответила", failure=error.failure.value)
            raise StructuredLlmError(error.failure.value, error.status) from error
        if result.finish_reason == "length":
            raise StructuredLlmError("answer_truncated")
        return object_of(result.text)


def object_of(text: str) -> dict[str, Any]:
    """The one JSON object of an answer, tolerating a fenced block around it."""
    body = text.strip()
    if body.startswith("```"):
        body = body.removeprefix("```json").removeprefix("```")
        body = body[: body.rfind("```")] if "```" in body else body
    start, end = body.find("{"), body.rfind("}")
    if start < 0 or end < start:
        raise StructuredLlmError("invalid_json")
    try:
        parsed = json.loads(body[start : end + 1])
    except ValueError as error:
        raise StructuredLlmError("invalid_json") from error
    if not isinstance(parsed, dict):
        raise StructuredLlmError("invalid_json_object")
    return parsed
