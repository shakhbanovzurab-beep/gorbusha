"""Handling a core.ask_user call in a tool round: store the question and pause the run."""

from pydantic import JsonValue

from gorbusha.core.agent_tools.arguments import parse_arguments
from gorbusha.core.agent_tools.results import ToolError, ToolErrorCode
from gorbusha.core.ai.requests import ToolCall
from gorbusha.features.agent.application.clarifications import Clarifications, card_of
from gorbusha.features.agent.application.question_request import QuestionRequest
from gorbusha.features.agent.application.run_work import CallAnswer, RunWork, Step
from gorbusha.features.agent.application.tool_answers import (
    clarification_pending,
    error_content,
    step_detail,
)
from gorbusha.features.agent.application.tool_offer import TurnOffer
from gorbusha.features.agent.application.turn_task import Emitter, TurnPayload
from gorbusha.features.agent.domain.core_tools import ASK_USER
from gorbusha.features.agent.domain.stream import EventKind
from gorbusha.features.agent.domain.threads import StepStatus
from gorbusha.features.agent.infrastructure.prompts import CLARIFICATION_ASKING


def ask_index_of(
    offer: TurnOffer, calls: tuple[ToolCall, ...], refusals: dict[int, str]
) -> int | None:
    """The first valid core.ask_user call of the round, if any."""
    for index, call in enumerate(calls):
        if index in refusals:
            continue
        offered = offer.tool(call.name)
        if offered is None or offered.spec.name != ASK_USER:
            continue
        if not isinstance(parse_arguments(offered.spec, call.arguments), ToolError):
            return index
    return None


async def clarification_round(
    parts: tuple[Clarifications, TurnPayload, RunWork, Emitter],
    offer: TurnOffer,
    calls: tuple[ToolCall, ...],
    refusals: dict[int, str],
    ask_index: int,
) -> tuple[CallAnswer, ...]:
    """Store one clarification, announce it and answer every call of the round."""
    clarifications, payload, work, emitter = parts
    call, offered = calls[ask_index], offer.tool(calls[ask_index].name)
    if offered is None:
        message = "вопрос без инструмента"
        raise RuntimeError(message)
    arguments = parse_arguments(offered.spec, call.arguments)
    if isinstance(arguments, ToolError):
        return tuple(
            CallAnswer(each.call_id, each.name, refusals.get(index) or clarification_pending())
            for index, each in enumerate(calls)
        )
    raw = arguments.model_dump(mode="json")
    try:
        record = await clarifications.ask(
            QuestionRequest(
                payload,
                call.call_id,
                str(raw.get("question") or ""),
                tuple(str(option) for option in raw.get("options") or []),
                bool(raw.get("allow_free_text", True)),
                bool(raw.get("allow_multiple", False)),
                work.taint,
                tuple(work.taint_sources),
            )
        )
    except ValueError:
        invalid = ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "question, options"})
        return tuple(
            CallAnswer(each.call_id, each.name, refusals.get(index) or error_content(invalid))
            for index, each in enumerate(calls)
        )
    seq = work.open_step()
    detail = step_detail(offered.spec, arguments)
    opened: dict[str, JsonValue] = {"id": f"step-{seq}", "seq": seq, "activity": offered.spec.name}
    await emitter.emit(EventKind.STEP_STARTED, opened | {"detail": detail})
    work.steps.append(Step(seq, offered.spec.name, detail, StepStatus.DONE.value, 0))
    await emitter.emit(EventKind.STEP_COMPLETED, opened | {"duration_ms": 0})
    await emitter.emit(EventKind.CLARIFICATION_REQUESTED, {"clarification": card_of(record)})
    work.clarification = record.id
    offer.called(offered)
    return tuple(
        CallAnswer(
            each.call_id,
            offered.spec.name if index == ask_index else each.name,
            CLARIFICATION_ASKING
            if index == ask_index
            else refusals.get(index) or clarification_pending(),
        )
        for index, each in enumerate(calls)
    )
