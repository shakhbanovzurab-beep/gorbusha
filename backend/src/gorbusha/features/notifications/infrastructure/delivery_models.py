"""What one push attempt carries between the queue, the worker and the push service."""

from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal, Protocol
from uuid import UUID

from gorbusha.features.notifications.domain.categories import NotificationCategory
from gorbusha.features.notifications.domain.delivery import PushOutcome
from gorbusha.features.notifications.infrastructure.sealing import PushCredentials

type Urgency = Literal["normal", "high"]
# Срочный push будит телефон в режиме экономии; остальное ждёт, пока он проснётся сам.
URGENT: Final = frozenset({NotificationCategory.CALLS, NotificationCategory.MESSAGES})
LONGEST_TTL_SECONDS: Final = 86_400


@dataclass(frozen=True, slots=True)
class PushOptions:
    """How long the push service keeps the push and how hard it tries."""

    ttl_seconds: int = LONGEST_TTL_SECONDS
    urgency: Urgency = "normal"


class PushGateway(Protocol):
    """Sends one payload to one subscription."""

    async def send(
        self, credentials: PushCredentials, payload: str, options: PushOptions
    ) -> PushOutcome:
        """POST the payload and classify the result."""
        ...


@dataclass(frozen=True, slots=True)
class ClaimedDelivery:
    """A due delivery handed to the worker."""

    delivery_id: UUID
    user_id: UUID


@dataclass(frozen=True, slots=True)
class PreparedAttempt:
    """What the task needs outside its first transaction."""

    attempts: int
    payload: str
    credentials: PushCredentials
    category: NotificationCategory
    options: PushOptions


def options_of(
    category: NotificationCategory, expires_at: datetime | None, now: datetime
) -> PushOptions:
    """High urgency for people waiting for an answer; no longer life than the push is useful."""
    left = LONGEST_TTL_SECONDS if expires_at is None else int((expires_at - now).total_seconds())
    return PushOptions(
        max(0, min(left, LONGEST_TTL_SECONDS)), "high" if category in URGENT else "normal"
    )
