"""Rules of a clarifying question Leo asks inside a run."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum
from typing import Final

QUESTION_MAX: Final = 300
OPTION_MAX: Final = 120
OPTIONS_MIN: Final = 2
OPTIONS_MAX: Final = 5
ANSWER_MAX: Final = 500
# Выбранные варианты и свой текст хранятся одной строкой, каждый с новой строки.
ANSWER_LINES_MAX: Final = OPTIONS_MAX * (OPTION_MAX + 1) + ANSWER_MAX
CLARIFICATION_EXPIRY: Final = timedelta(hours=1)
PAUSED_NOTE: Final = "Clarification requested"


class ClarificationStatus(StrEnum):
    """Where a clarifying question stands."""

    PROPOSED = "proposed"
    ANSWERED = "answered"
    EXPIRED = "expired"
    SUPERSEDED = "superseded"


TERMINAL: Final = frozenset(
    {
        ClarificationStatus.ANSWERED,
        ClarificationStatus.EXPIRED,
        ClarificationStatus.SUPERSEDED,
    }
)


@dataclass(frozen=True, slots=True)
class QuestionForm:
    """What a question accepts as its answer."""

    options: Sequence[str]
    allow_free_text: bool
    allow_multiple: bool


@dataclass(frozen=True, slots=True)
class PersonAnswer:
    """What the person chose and typed."""

    choices: tuple[str, ...] = ()
    text: str = ""


def one_line(text: str) -> str:
    """The text without line breaks and repeated spaces: a line is one answer."""
    return " ".join(text.split())


def answer_text(form: QuestionForm, answer: PersonAnswer) -> str | None:
    """The answer as it is stored, one chosen option per line; None when it does not fit."""
    chosen = set(answer.choices)
    picked = [option for option in form.options if option in chosen]
    typed = one_line(answer.text) if form.allow_multiple else answer.text.strip()
    if len(picked) != len(chosen) or len(typed) > ANSWER_MAX:
        return None
    if typed and not form.allow_free_text and typed not in form.options:
        return None
    lines = [*picked, typed] if typed and typed not in picked else picked
    if not lines or (len(lines) > 1 and not form.allow_multiple):
        return None
    return "\n".join(lines)
