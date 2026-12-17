"""Rules of a clarifying question Leo asks inside a run."""

from datetime import timedelta
from enum import StrEnum
from typing import Final

QUESTION_MAX: Final = 300
OPTION_MAX: Final = 120
OPTIONS_MIN: Final = 2
OPTIONS_MAX: Final = 5
ANSWER_MAX: Final = 500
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
