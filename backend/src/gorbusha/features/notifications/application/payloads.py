"""Task payloads of notifications: a delivery id and a recipient-account fanout."""

from typing import Literal
from uuid import UUID

from pydantic import Field

from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.features.notifications.domain.categories import NotificationCategory


class SendPushPayload(ScopedTaskPayload):
    """One delivery to attempt; the person's scope is in the payload."""

    delivery_id: UUID


class FanoutPayload(ScopedTaskPayload):
    """One business event to fan out to the active people of an account."""

    recipient_org_id: UUID
    target_panel: Literal["dashboard", "store"]
    category: NotificationCategory
    dedupe_key: str = Field(min_length=1, max_length=128)
    status: str | None = Field(default=None, max_length=32)
    exclude_user_id: UUID | None = None
