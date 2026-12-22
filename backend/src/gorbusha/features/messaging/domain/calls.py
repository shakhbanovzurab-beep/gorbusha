"""The life of a one-to-one call as the server keeps it (ADR 0112).

A call rings for a limited time, is active while at least one side keeps saying so, and ends
exactly once with one outcome. The browsers negotiate media between themselves; they never
decide which of two answers won or whether a call was missed.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Final
from uuid import UUID


class CallState(StrEnum):
    """Where a call is."""

    RINGING = "ringing"
    ACTIVE = "active"
    ENDED = "ended"


class CallOutcome(StrEnum):
    """How a finished call reads in the thread."""

    ENDED = "ended"
    MISSED = "missed"
    DECLINED = "declined"


# Столько звонит вызов: успеть достать телефон и открыть приложение из уведомления.
RING_FOR: Final = timedelta(seconds=60)
# Стороны подтверждают звонок каждые 20 секунд; без подтверждений он закрывается через 90.
SILENCE: Final = timedelta(seconds=90)
# Через сколько обход повторяет сервисное сообщение, если процесс упал до его записи.
RECORD_AGAIN: Final = timedelta(seconds=30)
KEEP_ENDED: Final = timedelta(days=30)
LONGEST_CALL: Final = 86_400
DEVICE_MAX: Final = 64


@dataclass(frozen=True, slots=True)
class CallFacts:
    """A call as the services pass it on."""

    id: UUID
    conversation_id: UUID
    store_org_id: UUID
    supplier_org_id: UUID
    caller_org_id: UUID
    caller_user_id: UUID
    answerer_user_id: UUID | None
    media: str
    state: CallState
    outcome: CallOutcome | None
    answered_at: datetime | None
    ended_at: datetime | None
    deadline_at: datetime | None

    @property
    def callee_org_id(self) -> UUID:
        """The account that was called."""
        store = self.caller_org_id == self.store_org_id
        return self.supplier_org_id if store else self.store_org_id

    @property
    def duration(self) -> int:
        """Whole seconds of conversation; zero for a call nobody answered."""
        if self.answered_at is None or self.ended_at is None:
            return 0
        seconds = int((self.ended_at - self.answered_at).total_seconds())
        return max(0, min(seconds, LONGEST_CALL))


def outcome_of(state: CallState, *, by_caller: bool) -> CallOutcome:
    """What hanging up means: a cancelled ring is missed, a refused one is declined."""
    if state is CallState.ACTIVE:
        return CallOutcome.ENDED
    return CallOutcome.MISSED if by_caller else CallOutcome.DECLINED
