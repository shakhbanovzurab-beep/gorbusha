"""The platform operator's tools: who the operator is, and how an admin operation is carded.

The admin is not a person's account (ADR 0049): the operator's Leo acts under one fixed id
(ADR 0068 AG-D5). A slice that offers the operator a tool marks its spec `operator`, and every
handler refuses any other caller, whatever offered it. An admin operation — blocking an
account, answering a ticket, a promo code — is a write on a card (ADR 0098 LO-D6), worded by
`operator_wording` and bound by `core.idempotency.operator_writes`.
"""

from http import HTTPStatus
from typing import Final
from uuid import UUID

from pydantic import BaseModel

from gorbusha.core.agent_tools.bindings import RunHandler
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.previews import Localized, PreviewField, PreviewWording
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope

PLATFORM_OPERATOR_ID: Final = UUID("01a10000-0000-7000-8000-00000000ad31")
SUBJECT: Final = "subject"
DETAILS: Final = "details"
TEXT: Final = "text"
# Ответ HTTP-ошибки среза — код ошибки, который модель знает.
ERROR_CODES: Final = {
    HTTPStatus.NOT_FOUND: ToolErrorCode.NOT_FOUND,
    HTTPStatus.CONFLICT: ToolErrorCode.CONFLICT,
    HTTPStatus.FORBIDDEN: ToolErrorCode.FORBIDDEN,
    HTTPStatus.UNPROCESSABLE_ENTITY: ToolErrorCode.INVALID_ARGUMENTS,
    HTTPStatus.BAD_REQUEST: ToolErrorCode.INVALID_ARGUMENTS,
}
SUBJECT_LABEL: Final[Localized] = {
    "en": "Concerns", "ru": "Кого касается", "de": "Betrifft", "fr": "Concerne",
    "es": "Afecta a", "it": "Riguarda", "pt-BR": "Refere-se a", "nl": "Betreft", "tr": "İlgili",
    "ar": "يخص", "hi": "किससे संबंधित", "id": "Terkait", "ja": "対象", "ko": "대상",
    "vi": "Liên quan", "zh-Hant": "對象",
}  # fmt: skip
DETAILS_LABEL: Final[Localized] = {
    "en": "Details", "ru": "Подробности", "de": "Details", "fr": "Détails", "es": "Detalles",
    "it": "Dettagli", "pt-BR": "Detalhes", "nl": "Details", "tr": "Ayrıntılar", "ar": "التفاصيل",
    "hi": "विवरण", "id": "Rincian", "ja": "詳細", "ko": "세부 정보", "vi": "Chi tiết",
    "zh-Hant": "詳細資料",
}  # fmt: skip


def is_platform_operator(scope: TenancyScope) -> bool:
    """Whether the scope is the platform operator's."""
    return scope.user_id == PLATFORM_OPERATOR_ID


def operator_only[I: BaseModel, O: BaseModel](run: RunHandler[I, O]) -> RunHandler[I, O]:
    """The handler, for the operator alone: anyone else is refused, whatever offered it."""

    async def guarded(arguments: I, context: ToolContext) -> ToolResult[O]:
        if not is_platform_operator(context.scope):
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        return await run(arguments, context)

    return guarded


def operator_wording(key: str, title: Localized, *, text: bool = False) -> PreviewWording:
    """An admin operation's card: its title, whom it concerns and its details, and the text
    it sends when it sends one."""
    params = (SUBJECT, DETAILS, TEXT) if text else (SUBJECT, DETAILS)
    return PreviewWording(
        key=key,
        params=params,
        title=title,
        fields=(PreviewField(SUBJECT, SUBJECT_LABEL), PreviewField(DETAILS, DETAILS_LABEL)),
        body=TEXT if text else None,
    )


def error_of(error: AppError) -> ToolErrorCode:
    """The tool's error for a slice's refusal."""
    return ERROR_CODES.get(error.status, ToolErrorCode.FAILED)
