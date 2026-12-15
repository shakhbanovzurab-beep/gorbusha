"""Leo's model for Mail through the platform's AI port (ADR 0034, ADR 0100).

The model is the person's Leo model (Settings > Leo, studio's `leo` role) within their plan;
the call is paid by that person, needs their cross-border consent, is sent only to endpoints
that keep nothing, and answers one JSON object of a strict schema. Without consent, a model
or tokens the call raises `LeoUnavailableError` with a code the cabinet explains.
"""

import json
from dataclasses import dataclass
from datetime import timedelta
from http import HTTPStatus
from typing import Any, Final
from uuid import UUID

import structlog

from gorbusha.core.ai.calls import CallContext, CallOrigin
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
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.billing.contracts import ENTITLEMENTS
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER, CONSENT_READER
from gorbusha.features.studio.contracts import (
    MODEL_ROUTES,
    ModelRole,
    ModelRoleUnconfiguredError,
    RoutePerson,
    TokenLimitError,
)

log = structlog.stdlib.get_logger(__name__)
DEFAULT_LANGUAGE: Final = "en"


class LeoUnavailableError(AppError):
    """Leo cannot answer in Mail now (409 `leo_<reason>`); `reason` says why, for the cabinet."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"leo_{reason}", HTTPStatus.CONFLICT)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class ModelCall:
    """One question to Leo's model: who pays, why, and what it must answer."""

    org_id: UUID
    user_id: UUID
    feature: str
    origin: CallOrigin
    system: str
    user: str
    schema_name: str
    schema: dict[str, Any]
    max_tokens: int
    deadline: timedelta
    temperature: float = 0.2


@dataclass(frozen=True, slots=True)
class Person:
    """The person a call is made for: their language and timezone."""

    language: str
    timezone: str


class MailModel:
    """Asks Leo's model for structured answers about mail."""

    def __init__(self, ai: AiProviders, transactions: Transactions, ports: PortDirectory) -> None:
        self._ai = ai
        self._transactions = transactions
        self._ports = ports

    async def person(self, org_id: UUID, user_id: UUID) -> Person:
        """The person's language and timezone from their profile."""
        async with self._transactions.begin(
            TenancyScope(user_id, org_id), read_only=True
        ) as session:
            profile = await self._ports.get(ACCOUNT_PROFILE_READER).profile(session, user_id)
        if profile is None:
            return Person(DEFAULT_LANGUAGE, "UTC")
        return Person(profile.language or DEFAULT_LANGUAGE, profile.timezone or "UTC")

    async def ask(self, call: ModelCall) -> dict[str, Any]:
        """The model's object for the call."""
        scope = TenancyScope(call.user_id, call.org_id)
        routes = self._ports.all(MODEL_ROUTES)
        if not routes:
            raise LeoUnavailableError("model_role_unconfigured")
        plan = await self._ports.get(ENTITLEMENTS).snapshot(call.user_id)
        async with self._transactions.begin(scope, read_only=True) as session:
            if not await self._ports.get(CONSENT_READER).cross_border(session, call.user_id):
                raise LeoUnavailableError("consent_required")
            try:
                resolved = await routes[0].route(
                    session, RoutePerson(call.user_id, plan), ModelRole.LEO
                )
            except ModelRoleUnconfiguredError as error:
                raise LeoUnavailableError("model_role_unconfigured") from error
            except TokenLimitError as error:
                raise LeoUnavailableError("token_limit") from error
        request = ChatRequest(
            messages=(
                ChatMessage(Role.SYSTEM, (TextPart(call.system),)),
                ChatMessage(Role.USER, (TextPart(call.user),)),
            ),
            max_output_tokens=min(call.max_tokens, resolved.max_tokens or call.max_tokens),
            temperature=call.temperature if resolved.temperature is not None else None,
            reasoning=ReasoningEffort.MINIMAL,
            response_schema=ResponseSchema(call.schema_name, call.schema),
            zero_retention=True,
        )
        context = CallContext(
            effect_key=f"{call.feature}:{new_id()}",
            feature=call.feature,
            call_class=resolved.call_class,
            origin=call.origin,
            scope=scope,
            cross_border_consent=True,
            deadline=call.deadline,
        )
        try:
            result = await self._ai.chat(context, resolved.route, request)
        except AiCallError as error:
            log.warning(
                "Модель Leo в почте не ответила", feature=call.feature, failure=error.failure.value
            )
            raise LeoUnavailableError("model_failed") from error
        if result.finish_reason == "length":
            raise LeoUnavailableError("answer_truncated")
        return object_of(result.text)


def object_of(text: str) -> dict[str, Any]:
    """The one JSON object of an answer, tolerating a fenced block around it."""
    body = text.strip()
    start, end = body.find("{"), body.rfind("}")
    if start < 0 or end < start:
        raise LeoUnavailableError("invalid_answer")
    try:
        parsed = json.loads(body[start : end + 1])
    except ValueError as error:
        raise LeoUnavailableError("invalid_answer") from error
    if not isinstance(parsed, dict):
        raise LeoUnavailableError("invalid_answer")
    return parsed
