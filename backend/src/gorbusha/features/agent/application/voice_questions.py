"""`core.ask_user` in a voice conversation: Leo asks aloud and listens for the answer."""

import json
from typing import Final

from gorbusha.core.agent_tools.arguments import parse_arguments
from gorbusha.core.agent_tools.results import ToolError, ToolErrorCode
from gorbusha.features.agent.application.run_work import RunWork, Step
from gorbusha.features.agent.application.tool_answers import error_content, step_detail
from gorbusha.features.agent.application.tool_offer import TurnOffer
from gorbusha.features.agent.application.tool_registry import wire_name
from gorbusha.features.agent.contracts.voice import VoiceEvents
from gorbusha.features.agent.domain.core_tools import ASK_USER
from gorbusha.features.agent.domain.threads import StepStatus
from gorbusha.features.agent.infrastructure.voice_prompts import ASK_ALOUD

ASK_USER_WIRE: Final = wire_name(ASK_USER)


async def ask_aloud(offer: TurnOffer, work: RunWork, events: VoiceEvents, arguments: str) -> str:
    """Tell the live model to ask the question aloud; no card or paused run is left behind."""
    offered = offer.tool(ASK_USER_WIRE)
    if offered is None:
        return error_content(ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "question"}))
    parsed = parse_arguments(offered.spec, arguments)
    if isinstance(parsed, ToolError):
        return error_content(parsed)
    raw = parsed.model_dump(mode="json")
    question = str(raw.get("question") or "").strip()
    options = [str(option).strip() for option in raw.get("options") or []]
    if not question or not options or "" in options or len(set(options)) != len(options):
        invalid = ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "question, options"})
        return error_content(invalid)
    seq = work.open_step()
    detail = step_detail(offered.spec, parsed)
    await events.step(offered.spec.name, "running")
    work.steps.append(Step(seq, offered.spec.name, detail, StepStatus.DONE.value, 0))
    work.calls_count += 1
    work.tool_rounds += 1
    offer.called(offered)
    work.note_tool(offered.spec.name)
    await events.step(offered.spec.name, "done")
    answer: dict[str, object] = {
        "status": "asking",
        "question": question,
        "options": options,
        "allow_free_text": bool(raw.get("allow_free_text", True)),
        "allow_multiple": bool(raw.get("allow_multiple", False)),
        "instruction": ASK_ALOUD,
    }
    return json.dumps(answer, ensure_ascii=False)
