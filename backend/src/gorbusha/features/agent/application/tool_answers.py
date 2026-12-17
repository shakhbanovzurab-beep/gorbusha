"""What the model reads back for a call: a result, a digest, an error or a refusal (step 6).

Everything here is JSON the model reads as a prompt, so every word in it is registered English
text: the tools' own error texts, the agent's refusals and the digest's note. A result over its
budget becomes a digest naming its `result_ref`; a step shows the one argument its tool names.
"""

import json
from typing import Any, Final
from uuid import UUID

from pydantic import BaseModel, JsonValue

from gorbusha.core.agent_tools.results import ToolError
from gorbusha.core.agent_tools.spec import ToolSpec
from gorbusha.core.ai.requests import ToolCall
from gorbusha.features.agent.application.auto_actions import Carried
from gorbusha.features.agent.application.run_work import DETAIL_MAX
from gorbusha.features.agent.domain.budgets import estimate_tokens
from gorbusha.features.agent.domain.digests import compact, digest
from gorbusha.features.agent.infrastructure.autonomy_prompts import DONE, NOT_DONE, UNKNOWN
from gorbusha.features.agent.infrastructure.prompts import (
    CLARIFICATION_PENDING,
    CUT_RESULT,
    DUPLICATE_CALL,
    ONE_CHANGE,
    TOOL_FAILED_REPEATEDLY,
    TOOL_REPEATEDLY_CALLED,
)

# Запас на конверт дайджеста сверх его оценки: ссылка, флаги, имена урезанных списков.
ENVELOPE_SPARE: Final = 40
ONE_CHANGE_CODE: Final = "one_change"
TOOL_FAILED_REPEATEDLY_CODE: Final = "tool_failed_repeatedly"
TOOL_REPEATEDLY_CALLED_CODE: Final = "tool_repeatedly_called"


def error_content(error: ToolError) -> str:
    """A tool's typed error, with its registered text and its parameters."""
    return compact({"error": {"code": error.code.value, "message": error.text, **error.params}})


def refusal_content(code: str, text: str) -> str:
    """The agent's refusal of a call that did not run."""
    return compact({"error": {"code": code, "message": text}})


def duplicate_content() -> str:
    """The answer to a call whose exact tool and arguments already ran in this turn."""
    return refusal_content("duplicate_call", DUPLICATE_CALL)


def tool_failed_repeatedly() -> str:
    """The refusal of a tool that already failed twice in a row in this run."""
    return refusal_content(TOOL_FAILED_REPEATEDLY_CODE, TOOL_FAILED_REPEATEDLY)


def tool_repeated_too_often() -> str:
    """The refusal of a tool that already reached its successful-call limit in this run."""
    return refusal_content(TOOL_REPEATEDLY_CALLED_CODE, TOOL_REPEATEDLY_CALLED)


def answer_refused(content: str) -> bool:
    """Whether a tool answer is a typed error or refusal, so the call kept no effect."""
    try:
        value = json.loads(content)
    except ValueError:
        return False
    if not isinstance(value, dict) or set(value) != {"error"}:
        return False
    error = value["error"]
    return isinstance(error, dict) and isinstance(error.get("code"), str)


def digest_content(value: JsonValue, budget: int, ref: UUID, cites: list[JsonValue]) -> str:
    """A result cut to its budget, with the ref of the whole and its sources whole; the
    skeleton only when even the cut does not fit."""
    envelope: dict[str, JsonValue] = {"truncated": True, "result_ref": str(ref), "note": CUT_RESULT}
    if cites:
        envelope["sources"] = cites
    room = budget - estimate_tokens(compact(envelope)) - ENVELOPE_SPARE
    cut = digest(value, room) if room > 0 else None
    if cut is not None:
        envelope |= {"omitted": dict(cut.omitted), "result": cut.value}
    return compact(envelope)


def step_detail(spec: ToolSpec[Any, Any], arguments: BaseModel) -> str | None:
    """The argument a step shows, cut short; None when the tool names none."""
    if spec.step_detail is None:
        return None
    value = getattr(arguments, spec.step_detail, None)
    if not isinstance(value, str | int) or isinstance(value, bool) or value == "":
        return None
    text = str(value)
    return text if len(text) <= DETAIL_MAX else text[: DETAIL_MAX - 1] + "…"


def named(call: ToolCall, round_number: int, index: int) -> ToolCall:
    """The call with an id: a provider that sent none gets one, so its answer can name it."""
    if call.call_id:
        return call
    return ToolCall(f"leo-{round_number}-{index}", call.name, call.arguments)


def one_change() -> str:
    """The refusal of a second card call while one card waits."""
    return refusal_content(ONE_CHANGE_CODE, ONE_CHANGE)


def clarification_pending() -> str:
    """The refusal of calls beside a clarifying question that pauses the run."""
    return refusal_content("clarification_pending", CLARIFICATION_PENDING)


def read_back(carried: Carried) -> str:
    """What the model reads of a change it made: the slice's answer, its refusal, or unknown."""
    result = carried.result
    if result is None:
        return UNKNOWN
    if result.error is not None:
        return NOT_DONE.format(error=error_content(result.error))
    output = result.output.model_dump(mode="json") if result.output is not None else {}
    return DONE.format(result=compact(output))
