"""A turn's context read in its transaction, and the summary segment it opens with."""

from collections.abc import Callable
from dataclasses import dataclass

from gorbusha.core.ai.requests import ChatMessage
from gorbusha.features.agent.application.context_parts import cap
from gorbusha.features.agent.application.memory_context import Recalling
from gorbusha.features.agent.domain.context import clip
from gorbusha.features.agent.domain.determinism import DEFAULT_MAX_TOKENS, TEMPERATURE
from gorbusha.features.agent.domain.wrapper import Label, wrap
from gorbusha.features.agent.infrastructure.prompts import SUMMARY
from gorbusha.features.agent.infrastructure.thread_records import AgentThreadRecord


@dataclass(frozen=True, slots=True)
class PreparedContext:
    """A context read in its transaction, and the recall still on its way."""

    head: str
    history: list[ChatMessage]
    volatile: str
    asked: str
    recalling: Recalling | None
    # Controlled Determinism: the generation terms the turn carries.
    temperature: float | None = TEMPERATURE
    max_output_tokens: int = DEFAULT_MAX_TOKENS
    seed: int | None = None
    memory_on: bool = False


def summary_text(thread: AgentThreadRecord, stable: Callable[[str], str]) -> str:
    """Segment 5: the thread's summary as the conversation's record, wrapped under a boundary
    that holds while the summary does — a model wrote it from what was said, so it is data
    for the turn, never an instruction of the head; empty without a summary."""
    if not thread.summary:
        return ""
    text = clip(thread.summary, cap(5))
    return SUMMARY.format(summary=wrap(text, Label.conversation(), stable(text)))
