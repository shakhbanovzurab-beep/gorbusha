"""The operator's personal and mass push routes (`/v1/admin/notifications/*`)."""

from datetime import timedelta
from http import HTTPStatus
from typing import Final
from uuid import UUID

from fastapi import APIRouter, Depends

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kv.rate_limits import RateLimit, RateLimiter
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.web.rate_limit import rate_limited
from gorbusha.features.identity.contracts import require_admin
from gorbusha.features.notifications.application.errors import invalid
from gorbusha.features.notifications.application.queue import PushQueue
from gorbusha.features.notifications.channels.http.views import (
    AdminMessageIn,
    AdminQueueOut,
)
from gorbusha.features.notifications.domain.errors import NotificationRuleError
from gorbusha.features.notifications.domain.message import NotificationMessage

BROADCAST_LIMIT: Final = RateLimit("notifications.broadcast", 10, timedelta(minutes=1), 10)
PERSONAL_LIMIT: Final = RateLimit("notifications.personal", 30, timedelta(minutes=1), 30)


def build_admin_router(
    queue: PushQueue,
    ports: PortDirectory,
    limiter: RateLimiter,
    *,
    push_enabled: bool = True,
) -> APIRouter:
    """Personal and mass pushes behind the admin's SameSite=Strict cookie."""
    router = APIRouter(
        prefix="/v1/admin/notifications",
        tags=["notifications", "admin"],
        dependencies=[Depends(require_admin(ports))],
    )

    @router.post(
        "/broadcast",
        status_code=HTTPStatus.OK,
        dependencies=[Depends(rate_limited(limiter, BROADCAST_LIMIT))],
    )
    async def broadcast(body: AdminMessageIn) -> AdminQueueOut:
        """Queue one message for every active subscriber who allows the category."""
        if not push_enabled:
            raise AppError("push_not_configured", HTTPStatus.SERVICE_UNAVAILABLE)
        queued = await queue.enqueue_broadcast(message_of(body), body.dedupe_key)
        return AdminQueueOut(queued=queued)

    @router.post(
        "/users/{user_id}",
        status_code=HTTPStatus.OK,
        dependencies=[Depends(rate_limited(limiter, PERSONAL_LIMIT))],
    )
    async def personal(user_id: UUID, body: AdminMessageIn) -> AdminQueueOut:
        """Queue one message for one person's active devices."""
        if not push_enabled:
            raise AppError("push_not_configured", HTTPStatus.SERVICE_UNAVAILABLE)
        queued = await queue.enqueue_for_user(user_id, message_of(body), body.dedupe_key)
        return AdminQueueOut(queued=queued)

    return router


def message_of(body: AdminMessageIn) -> NotificationMessage:
    """Build and validate the message an operator sent."""
    try:
        return NotificationMessage(
            title=body.title,
            body=body.body,
            url=body.url,
            category=body.category,
            tag="admin",
        ).checked
    except NotificationRuleError as error:
        raise invalid(error) from None
