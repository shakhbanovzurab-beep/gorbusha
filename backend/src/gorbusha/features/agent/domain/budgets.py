"""How much a run may read and how long it may go on (Leo §7.3, §8.3; ADR 0031).

The model's input is split into eight segments with hard caps, ordered from the most static
to the most volatile so the provider's prefix cache covers as much as possible; time and the
surface go last. A round may call at most eight tools; after the fourth round the model is
asked to conclude, and the tenth has no tools — a turn the person asked to think longer has
twice the rounds. A tool result over its budget enters the
context as a digest; the rest is paged with `read_result`. Token counts here are estimates
for budgeting — the provider reports the real ones — and never depend on the text's language.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

SOFT_ROUNDS: Final = 4
# Предохранитель от бесконечного цикла, а не рабочий предел длинной задачи: ход может
# идти сотнями раундов и сегментов, пока модель не закончит.
HARD_ROUNDS: Final = 100
# «Думать дольше»: вдвое больше раундов до просьбы закончить и до раунда без инструментов.
DEEP_SOFT_ROUNDS: Final = 2 * SOFT_ROUNDS
DEEP_HARD_ROUNDS: Final = 2 * HARD_ROUNDS
CALLS_PER_ROUND: Final = 8
# A tool that failed this many times in a row in one run is not called again: the model gets
# a refusal to keep it from turning a broken dependency into a storm of retries.
FAILED_CALLS_PER_TOOL: Final = 2
# Доля сегмента недавних сообщений, после которой фон сворачивает старые ходы в сводку.
COMPACTION_SHARE: Final = 0.7
# Байт UTF-8 на токен: латиница ≈ 3–4 символа на токен, кириллица ≈ 2, CJK ≈ 1 — с запасом.
BYTES_PER_TOKEN: Final = 3


class Segment(StrEnum):
    """A part of the model's input, from the most static to the most volatile."""

    POLICY = "policy"
    TOOLS = "tools"
    SKILL = "skill"
    PROFILE = "profile"
    SUMMARY = "summary"
    RECENT = "recent"
    VOLATILE = "volatile"
    QUESTION = "question"


# Политика со слоем платформы и профиль с личным контекстом — по ST-D7 (ADR 0074).
SEGMENT_CAPS: Final[dict[Segment, int]] = {
    Segment.POLICY: 2_500,
    Segment.TOOLS: 4_500,
    Segment.SKILL: 1_500,
    Segment.PROFILE: 3_200,
    Segment.SUMMARY: 1_000,
    Segment.RECENT: 5_000,
    Segment.VOLATILE: 2_500,
    Segment.QUESTION: 4_000,
}


def estimate_tokens(text: str) -> int:
    """A conservative token count of a text in any language: its UTF-8 bytes over three."""
    return math.ceil(len(text.encode()) / BYTES_PER_TOKEN)


@dataclass(frozen=True, slots=True)
class RoundPolicy:
    """What the model may do in a round."""

    tools: bool
    # Попросить модель закончить: раунды сверх мягкого предела.
    conclude: bool


def round_policy(round_number: int, *, think_longer: bool = False) -> RoundPolicy:
    """Rounds count from 1: from the fifth Leo is reminded to stay on task; the hundredth
    (two hundredth to think longer) is the last safety ceiling without tools."""
    if round_number < 1:
        message = "раунды считаются с первого"
        raise ValueError(message)
    soft, hard = (
        (DEEP_SOFT_ROUNDS, DEEP_HARD_ROUNDS) if think_longer else (SOFT_ROUNDS, HARD_ROUNDS)
    )
    return RoundPolicy(tools=round_number < hard, conclude=round_number > soft)


def recent_window(newest_first: Sequence[int], cap: int = SEGMENT_CAPS[Segment.RECENT]) -> int:
    """How many of the newest messages fit the cap, given their token counts newest first.

    The thread's history is cut by tokens, never by a count of messages; a message that does
    not fit ends the window, so the window is always the newest contiguous run.
    """
    used = 0
    for taken, tokens in enumerate(newest_first):
        if used + tokens > cap:
            return taken
        used += tokens
    return len(newest_first)


def needs_compaction(recent_tokens: int, cap: int = SEGMENT_CAPS[Segment.RECENT]) -> bool:
    """Whether the recent messages passed 70% of their cap, so the summary should fold them."""
    return recent_tokens > cap * COMPACTION_SHARE


def over_budget(tokens: int, budget: int) -> bool:
    """Whether a tool's result enters the context as a digest rather than whole."""
    return tokens > budget
