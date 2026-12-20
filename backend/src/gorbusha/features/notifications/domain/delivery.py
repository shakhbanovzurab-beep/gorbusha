"""Retry timing and the closed outcomes of one push delivery."""

from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum
from typing import Final

MAX_ATTEMPTS: Final = 8
FIRST_PAUSE: Final = timedelta(seconds=30)
LONGEST_PAUSE: Final = timedelta(hours=1)
SENDING_LEASE: Final = timedelta(minutes=5)
SWEEP_LEASE: Final = timedelta(seconds=60)
PAYLOAD_LIMIT: Final = 3500


class OutcomeKind(StrEnum):
    """What the push service said about one attempt."""

    SENT = "sent"
    EXPIRED = "expired"
    RETRY = "retry"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class PushOutcome:
    """The classified result of one send attempt."""

    kind: OutcomeKind
    http_status: int | None = None
    error_code: str | None = None


def pause_after(attempts: int) -> timedelta:
    """Thirty seconds after the first attempt, doubling, at most an hour."""
    return min(FIRST_PAUSE * (1 << max(attempts - 1, 0)), LONGEST_PAUSE)


def outcome_of_status(status: int) -> PushOutcome:
    """Classify an HTTP answer of the push service."""
    if 200 <= status < 300:
        return PushOutcome(OutcomeKind.SENT, status)
    if status in (404, 410):
        return PushOutcome(OutcomeKind.EXPIRED, status, f"http_{status}")
    if status == 429:
        return PushOutcome(OutcomeKind.RETRY, status, "http_429")
    if status >= 500:
        return PushOutcome(OutcomeKind.RETRY, status, "http_5xx")
    return PushOutcome(OutcomeKind.FAILED, status, "http_4xx")
