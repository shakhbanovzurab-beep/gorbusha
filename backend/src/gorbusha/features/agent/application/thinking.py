"""How much room a turn's answer has, and what "Think longer" changes (owner's request 2026-12-15).

Every answer may be twice as long as the model's configured limit; a turn the person asked to
think longer gets four times the limit — on a reasoning model the provider spends most of the
room on thinking at the highest effort, so the answer itself keeps room after it — always
within the model's own output limit. "Think longer" is more than an effort level: the model
reasons at its highest effort, may take twice the tool rounds before it is asked to conclude
(`budgets.round_policy`), and is told to plan, check its facts and logic against what its
tools return and review its draft before it answers. The turn's 180 s deadline stays: the
worker's hand-over waits for a run no longer than that.
"""

from dataclasses import replace
from typing import Final

from gorbusha.core.ai.requests import ChatRequest, ReasoningEffort, Role
from gorbusha.features.agent.application.plain_messages import text_message

ANSWER_ROOM: Final = 2
THINK_LONGER_ROOM: Final = 4
# Модель читает эти слова как просьбу человека: только английский (CLAUDE.md, Prompts).
THINK_LONGER_NOTE: Final = (
    "The person asked you to think longer about this request. Work through it deliberately "
    "before you answer: restate what is really asked and what a complete answer needs; plan "
    "the steps and gather every fact with your tools instead of assuming it; compare the "
    "options and their trade-offs; check each number, name and conclusion against what the "
    "tools returned and recompute any calculation; then review your draft for gaps, "
    "contradictions and unsupported claims and fix them. Answer only with the reviewed result, "
    "in the language of the person's question."
)


def answer_tokens(base: int, limit: int | None, *, think_longer: bool) -> int:
    """The answer's room: twice the configured limit, four times to think longer, never over
    the model's own output limit."""
    wanted = base * (THINK_LONGER_ROOM if think_longer else ANSWER_ROOM)
    return wanted if limit is None else max(1, min(wanted, limit))


def shaped(request: ChatRequest, limit: int | None, *, think_longer: bool) -> ChatRequest:
    """The turn's request with its answer's room, reasoning only when asked to think longer
    (ordinary turns explicitly disable the provider's default reasoning), and the note."""
    tokens = answer_tokens(request.max_output_tokens, limit, think_longer=think_longer)
    if not think_longer:
        reasoning = ReasoningEffort.NONE if request.reasoning is None else request.reasoning
        return replace(request, max_output_tokens=tokens, reasoning=reasoning)
    note = text_message(Role.USER, THINK_LONGER_NOTE)
    return replace(
        request,
        max_output_tokens=tokens,
        reasoning=ReasoningEffort.HIGH,
        messages=(*request.messages, note),
    )
