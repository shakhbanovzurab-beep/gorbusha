"""Value objects returned by notifications' services."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from gorbusha.features.notifications.domain.categories import NotificationPreferences


@dataclass(frozen=True, slots=True)
class PushSubscriptionView:
    """One active subscription of a person; the endpoint credentials never leave the server."""

    id: UUID
    device_name: str
    created_at: datetime
    updated_at: datetime
    last_success_at: datetime | None
    last_failure_at: datetime | None


@dataclass(frozen=True, slots=True)
class NotificationSettingsView:
    """What the notifications settings section shows: availability, switches and devices."""

    push_enabled: bool
    vapid_public_key: str | None
    preferences: NotificationPreferences
    subscriptions: tuple[PushSubscriptionView, ...]
