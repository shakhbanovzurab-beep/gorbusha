"""How much a run may read and how long it may go on (Leo §7.3, §8.3; ADR 0031, ADR 0104).

The model's input is split into eight segments with hard caps, ordered from the most static
to the most volatile so the provider's prefix cache covers as much as possible; time and the
surface go last. A tool result over its budget enters the context as a digest; the rest is
paged with `read_result`. There is no call, page or round ceiling: the model works until it
answers, pauses on a card or a clarifying question, is stopped, or hits a real platform limit
such as spend or a per-call timeout. Token counts here are estimates for budgeting — the
provider reports the real ones — and never depend on the text's language.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

# После стольких раундов модель перед каждым следующим сверяет прочитанное с просьбой.
SOFT_ROUNDS: Final = 2
# «Думать дольше»: сверка вдвое позже; жёсткого потолка нет ни там, ни там.
DEEP_SOFT_ROUNDS: Final = 2 * SOFT_ROUNDS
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
    # Первый вопрос и 250 слов сводки целиком в любом из языков: обрезанная сводка теряла
    # конец — то, что не закончено (LEO-engine, этап 5).
    Segment.SUMMARY: 2_000,
    Segment.RECENT: 5_000,
    Segment.VOLATILE: 2_500,
    Segment.QUESTION: 4_000,
}


def estimate_tokens(text: str) -> int:
    """A conservative token count of a text in any language: its UTF-8 bytes over three."""
    return math.ceil(len(text.encode()) / BYTES_PER_TOKEN)


@dataclass(frozen=True, slots=True)
class RoundPolicy:
    """What the model is told in a round: after the first ones, to weigh what it has."""

    # Попросить модель сверить найденное с просьбой: ответить или добрать всё недостающее разом.
    conclude: bool


def round_policy(round_number: int, *, think_longer: bool = False) -> RoundPolicy:
    """Rounds count from 1: from the third Leo is asked to weigh what it has against the
    request, then to answer or to take all that is missing; there is no hard round ceiling."""
    if round_number < 1:
        message = "раунды считаются с первого"
        raise ValueError(message)
    soft = DEEP_SOFT_ROUNDS if think_longer else SOFT_ROUNDS
    return RoundPolicy(conclude=round_number > soft)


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
