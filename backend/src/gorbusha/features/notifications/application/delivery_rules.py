"""Pure mapping of a send attempt's outcome to the stored delivery state."""

from datetime import datetime
from typing import Any

from gorbusha.features.notifications.domain.delivery import (
    MAX_ATTEMPTS,
    OutcomeKind,
    PushOutcome,
    pause_after,
)
from gorbusha.features.notifications.infrastructure.metrics import DeliveryOutcome


def outcome_label(attempts: int, outcome: PushOutcome) -> DeliveryOutcome:
    """The metric and transition name of one attempt."""
    if outcome.kind is OutcomeKind.SENT:
        return "sent"
    if outcome.kind is OutcomeKind.EXPIRED:
        return "expired"
    if outcome.kind is OutcomeKind.RETRY and attempts < MAX_ATTEMPTS:
        return "retried"
    return "failed"


def values_for(outcome: PushOutcome, attempts: int, now: datetime) -> dict[str, Any]:
    """The columns of a delivery after one attempt."""
    result = outcome_label(attempts, outcome)
    if result == "sent":
        return {
            "status": "sent",
            "finished_at": now,
            "sending_until": None,
            "last_status": outcome.http_status,
            "last_error_code": None,
        }
    if result == "expired":
        return {
            "status": "expired",
            "finished_at": now,
            "sending_until": None,
            "last_status": outcome.http_status,
            "last_error_code": outcome.error_code,
        }
    if result == "retried":
        return {
            "status": "queued",
            "finished_at": None,
            "sending_until": None,
            "run_at": now + pause_after(attempts),
            "last_status": outcome.http_status,
            "last_error_code": outcome.error_code,
        }
    return {
        "status": "failed",
        "finished_at": now,
        "sending_until": None,
        "last_status": outcome.http_status,
        "last_error_code": outcome.error_code,
    }
