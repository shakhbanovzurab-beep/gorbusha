"""Request and answer shapes of the notification routes."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from gorbusha.features.notifications.application.models import PushSubscriptionView
from gorbusha.features.notifications.domain.categories import (
    NotificationCategory,
    NotificationPreferences,
)

TITLE_MAX = 80
BODY_MAX = 500
URL_MAX = 512
ENDPOINT_MAX = 2048
DEDUPE_MAX = 128


class PushPreferencesOut(BaseModel):
    """The notification switches; a person starts with every switch on."""

    messages: bool
    calls: bool
    orders: bool
    support: bool
    announcements: bool


class PushPreferencesPatch(BaseModel):
    """The switches to change; omitted fields keep their value."""

    model_config = ConfigDict(extra="forbid")

    messages: bool | None = None
    calls: bool | None = None
    orders: bool | None = None
    support: bool | None = None
    announcements: bool | None = None


class PushKeysIn(BaseModel):
    """The browser-generated Web Push keys."""

    model_config = ConfigDict(extra="forbid")

    p256dh: Annotated[str, Field(min_length=1, max_length=256)]
    auth: Annotated[str, Field(min_length=1, max_length=256)]


class PushSubscriptionIn(BaseModel):
    """A PushSubscription as `toJSON()` produced it, with an optional device label."""

    model_config = ConfigDict(extra="forbid")

    endpoint: Annotated[str, Field(min_length=1, max_length=ENDPOINT_MAX)]
    keys: PushKeysIn
    device_name: Annotated[str | None, Field(max_length=80)] = None


class PushSubscriptionOut(BaseModel):
    """One registered device; the endpoint and keys stay on the server."""

    id: UUID
    device_name: str
    created_at: datetime
    last_success_at: datetime | None
    last_failure_at: datetime | None


class PushSettingsOut(BaseModel):
    """Server availability, the public VAPID key, switches and registered devices."""

    push_enabled: bool
    vapid_public_key: str | None
    preferences: PushPreferencesOut
    subscriptions: list[PushSubscriptionOut]


class UnsubscribeIn(BaseModel):
    """The browser endpoint to remove on sign-out."""

    model_config = ConfigDict(extra="forbid")

    endpoint: Annotated[str, Field(min_length=1, max_length=ENDPOINT_MAX)]


class TestPushOut(BaseModel):
    """How many delivery rows the test button queued."""

    queued: int


class AdminMessageIn(BaseModel):
    """A message the operator sends to one person or to every subscriber."""

    model_config = ConfigDict(extra="forbid")

    title: Annotated[str, Field(min_length=1, max_length=TITLE_MAX)]
    body: Annotated[str, Field(min_length=1, max_length=BODY_MAX)]
    url: Annotated[str, Field(min_length=1, max_length=URL_MAX)]
    category: NotificationCategory = NotificationCategory.ANNOUNCEMENTS
    dedupe_key: Annotated[str | None, Field(max_length=DEDUPE_MAX)] = None


class AdminQueueOut(BaseModel):
    """How many deliveries were queued."""

    queued: int


def preferences_out(preferences: NotificationPreferences) -> PushPreferencesOut:
    """The contract's shape of the switches."""
    return PushPreferencesOut(
        messages=preferences.messages,
        calls=preferences.calls,
        orders=preferences.orders,
        support=preferences.support,
        announcements=preferences.announcements,
    )


def subscription_out(view: PushSubscriptionView) -> PushSubscriptionOut:
    """The contract's shape of a subscription."""
    return PushSubscriptionOut(
        id=view.id,
        device_name=view.device_name,
        created_at=view.created_at,
        last_success_at=view.last_success_at,
        last_failure_at=view.last_failure_at,
    )


def changes_of(body: PushPreferencesPatch) -> dict[str, bool]:
    """Only the names present in the body, including explicit false."""
    names = body.model_fields_set
    values = body.model_dump()
    return {name: bool(values[name]) for name in names if values[name] is not None}
