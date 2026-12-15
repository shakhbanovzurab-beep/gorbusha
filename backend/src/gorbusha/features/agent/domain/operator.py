"""The platform operator's Leo in the admin panel (ADR 0068 AG-D5; agent step 16).

The admin is not a person's account (ADR 0049): their conversations with Leo are platform data,
kept under one fixed operator id, so the personal row-level security that keeps
every person's threads apart keeps the operator's apart too. A turn of the operator's is paid
by the platform's `admin_assistant` account, within its own ceilings, never by a plan; it is
answered in Russian, the admin panel's language. It is offered the tools whose spec is marked
`operator` — the platform's figures, every account's data and the admin panel's operations
(ADR 0098 LO-D6) — and of the core toolset what pages a result and loads a toolset. A person's
turn is never offered an operator tool, and every operator tool refuses any other caller.
"""

from typing import Any, Final
from uuid import UUID

from gorbusha.core.agent_tools.operator import PLATFORM_OPERATOR_ID
from gorbusha.core.agent_tools.spec import ToolSpec
from gorbusha.core.ai.calls import PlatformAccount
from gorbusha.core.kernel.tenancy import TenancyScope

OPERATOR_ID: Final = PLATFORM_OPERATOR_ID
OPERATOR_LANGUAGE: Final = "ru"
PLATFORM_TOOLSET: Final = "platform"
# Картинки оператора — свой набор: в наборе не больше восьми инструментов (Leo §8.1).
IMAGES_TOOLSET: Final = "images"
# Из ядра оператору нужно только дочитать хранимый результат и подгрузить набор.
OPERATOR_CORE_TOOLS: Final = frozenset({"core.read_result", "core.load_toolset"})


def is_operator(user_id: UUID | None) -> bool:
    """Whether the caller is the platform operator."""
    return user_id == OPERATOR_ID


def operator_scope() -> TenancyScope:
    """The operator's transactions, under the operator's id."""
    return TenancyScope(OPERATOR_ID)


def payer_of(scope: TenancyScope) -> tuple[TenancyScope | None, PlatformAccount | None]:
    """Who pays a model call made for the scope: the person, or for the operator the platform."""
    if is_operator(scope.user_id):
        return None, PlatformAccount.ADMIN_ASSISTANT
    return scope, None


def offered_to(spec: ToolSpec[Any, Any], *, operator: bool) -> bool:
    """Whether a tool may be offered: an operator tool to the operator only, and to the operator
    nothing else but what pages a result and loads a toolset."""
    if operator:
        return spec.operator or spec.name in OPERATOR_CORE_TOOLS
    return not spec.operator
