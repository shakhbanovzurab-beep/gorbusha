"""What ToolRound hands Clarifications to ask one question."""

from dataclasses import dataclass

from gorbusha.core.agent_tools.context import Taint
from gorbusha.features.agent.application.turn_task import TurnPayload


@dataclass(frozen=True, slots=True)
class QuestionRequest:
    """One clarifying question the model wants the person to answer."""

    payload: TurnPayload
    call_id: str
    question: str
    options: tuple[str, ...]
    allow_free_text: bool
    allow_multiple: bool
    taint: Taint
    taint_sources: tuple[str, ...]
