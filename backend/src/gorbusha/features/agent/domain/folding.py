"""Which of a conversation's messages the summary takes in, and in what portions (Leo §7.3).

The oldest messages past the newest 2 500 tokens are folded once the unfolded ones pass 70 % of
the recent segment; the last question with its answer is never among them, however long, because
the next question is about them. What is folded leaves the model's sight for good, so nothing is
cut away unread: a long fold is read in portions, one summary built on the other, and only a
single message longer than a portion's share is shortened.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final
from uuid import UUID

from gorbusha.features.agent.domain.budgets import estimate_tokens, needs_compaction
from gorbusha.features.agent.domain.context import clip
from gorbusha.features.agent.domain.threads import MessageRole

KEEP_TOKENS: Final = 2_500
PORTION_TOKENS: Final = 12_000
LINE_TOKENS: Final = 4_000
# Решение по карточке записывает сервер: без него сводка не знает, что было одобрено.
SPEAKERS: Final = {
    MessageRole.USER.value: "Person",
    MessageRole.ASSISTANT.value: "Leo",
    MessageRole.SERVER.value: "Gorbusha",
}


@dataclass(frozen=True, slots=True)
class Line:
    """A message of the conversation as the summary reads it."""

    message_id: UUID
    role: str
    text: str
    tokens: int

    @property
    def told(self) -> str:
        """The line with its speaker, shortened when it is longer than its share."""
        return f"{SPEAKERS[self.role]}: {clip(self.text, LINE_TOKENS)}"


def to_fold(lines: Sequence[Line]) -> list[Line]:
    """The oldest lines past the newest 2 500 tokens and before the last question, when the
    whole passes 70 % of the recent segment's cap."""
    if not needs_compaction(sum(line.tokens for line in lines)):
        return []
    kept, total = len(lines), 0
    while kept > 0 and total + lines[kept - 1].tokens <= KEEP_TOKENS:
        kept -= 1
        total += lines[kept].tokens
    asked = (i for i, line in enumerate(lines) if line.role == MessageRole.USER.value)
    return list(lines[: min(kept, max(asked, default=kept))])


def portion(lines: Sequence[Line]) -> list[Line]:
    """The first of the lines that one summary reads: at least one."""
    taken, total = 0, 0
    for line in lines:
        total += estimate_tokens(line.told)
        if taken and total > PORTION_TOKENS:
            break
        taken += 1
    return list(lines[:taken])
