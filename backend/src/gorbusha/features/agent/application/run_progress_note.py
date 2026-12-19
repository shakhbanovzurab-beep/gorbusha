"""The server note that carries a long turn's compressed progress (Leo §7.3; ADR 0103).

When earlier rounds no longer fit the model's input budget, they become a compact record:
what was called with which arguments, how it ended, the reference of the kept full result, a
short excerpt, what Leo wrote and the server notes of the turn. The note is a single user
message at the start of the remaining runtime conversation. It is deterministic and budgeted:
input choices go first, then excerpts, then the oldest entries, so the newest progress and its
result references survive even in a tight recovery stage.
"""

from dataclasses import dataclass
from typing import Final

from gorbusha.features.agent.domain.budgets import estimate_tokens
from gorbusha.features.agent.infrastructure.prompts import (
    CONTEXT_CALL,
    CONTEXT_COMPACTED,
    CONTEXT_EVENT,
    CONTEXT_EXCERPT,
    CONTEXT_OMITTED,
    CONTEXT_REFERENCE,
    CONTEXT_TEXT,
)

CALL: Final = "call"
TEXT: Final = "text"
EVENT: Final = "event"


@dataclass(frozen=True, slots=True)
class ProgressEntry:
    """One recorded step of a compressed part of the turn."""

    kind: str
    tool: str = ""
    arguments: str = ""
    outcome: str = ""
    reference: str | None = None
    excerpt: str = ""
    text: str = ""


def _line(entry: ProgressEntry, *, excerpts: bool) -> str:
    if entry.kind == CALL:
        ref = "" if entry.reference is None else CONTEXT_REFERENCE.format(ref=entry.reference)
        line = CONTEXT_CALL.format(
            tool=entry.tool, arguments=entry.arguments, outcome=entry.outcome, reference=ref
        )
        if excerpts and entry.excerpt:
            line += CONTEXT_EXCERPT.format(excerpt=entry.excerpt)
        return line
    template = CONTEXT_TEXT if entry.kind == TEXT else CONTEXT_EVENT
    return template.format(text=entry.text)


def _render(entries: tuple[ProgressEntry, ...], *, excerpts: bool, start: int = 0) -> str:
    lines = [CONTEXT_COMPACTED]
    if start:
        lines.append(CONTEXT_OMITTED.format(count=start))
    lines.extend(_line(entry, excerpts=excerpts) for entry in entries[start:])
    return "\n".join(lines)


def build_progress_note(entries: tuple[ProgressEntry, ...], budget: int) -> str | None:
    """The progress note within `budget` tokens, or None when even its header does not fit."""
    if not entries or budget <= 0 or estimate_tokens(CONTEXT_COMPACTED) >= budget:
        return None
    with_excerpts = _render(entries, excerpts=True)
    if estimate_tokens(with_excerpts) <= budget:
        return with_excerpts
    minimal = _render(entries, excerpts=False)
    if estimate_tokens(minimal) <= budget:
        return minimal
    total = len(entries)
    if estimate_tokens(_render(entries, excerpts=False, start=total)) > budget:
        return CONTEXT_COMPACTED if estimate_tokens(CONTEXT_COMPACTED) <= budget else None
    low, high = 1, total
    while low < high:
        middle = (low + high) // 2
        if estimate_tokens(_render(entries, excerpts=False, start=middle)) <= budget:
            high = middle
        else:
            low = middle + 1
    if low >= total:
        return None
    return _render(entries, excerpts=False, start=low)
