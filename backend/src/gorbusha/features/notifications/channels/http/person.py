"""The person's notification settings, subscriptions and test push."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import timedelta
from http import HTTPStatus
from typing import Annotated, Final, NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, params
from starlette.responses import Response

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kv.rate_limits import RateLimit, RateLimiter
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.web.rate_limit import RateLimitSubject, rate_limited
from gorbusha.features.identity.contracts import (
    ACCOUNT_PROFILE_READER,
    Principal,
    bearer_principal,
)
from gorbusha.features.notifications.application.models import NotificationSettingsView
from gorbusha.features.notifications.application.preferences import (
    NotificationPreferencesService,
)
from gorbusha.features.notifications.application.queue import PushQueue
from gorbusha.features.notifications.application.subscriptions import PushSubscriptions
from gorbusha.features.notifications.channels.http.views import (
    PushPreferencesOut,
    PushPreferencesPatch,
    PushSettingsOut,
    PushSubscriptionIn,
    PushSubscriptionOut,
    TestPushOut,
    UnsubscribeIn,
    changes_of,
    preferences_out,
    subscription_out,
)
from gorbusha.features.notifications.domain.subscription import PushSubscriptionDraft
from gorbusha.features.notifications.domain.texts import push_test_message

SETTINGS_LIMIT: Final = RateLimit("notifications.settings", 30, timedelta(minutes=1), 30)
SUBSCRIBE_LIMIT: Final = RateLimit("notifications.subscribe", 20, timedelta(minutes=1), 20)
SUBSCRIBE_ADDRESS_LIMIT: Final = RateLimit(
    "notifications.subscribe_address", 60, timedelta(minutes=1), 60
)
UNSUBSCRIBE_LIMIT: Final = RateLimit("notifications.unsubscribe", 30, timedelta(minutes=1), 30)
TEST_LIMIT: Final = RateLimit("notifications.test", 5, timedelta(minutes=1), 5)


@dataclass(frozen=True, slots=True)
class PersonParts:
    """What the person's notification routes work with."""

    preferences: NotificationPreferencesService
    subscriptions: PushSubscriptions
    queue: PushQueue
    transactions: Transactions
    ports: PortDirectory
    limiter: RateLimiter
    push_enabled: bool
    vapid_public_key: str | None


def build_person_router(parts: PersonParts) -> tuple[APIRouter, APIRouter]:
    """The settings router and the subscription router of a signed-in person."""
    signed_in = bearer_principal(parts.ports)

    async def subject(principal: Annotated[Principal, Depends(signed_in)]) -> str:
        return str(principal.user_id)

    limits = _limits(parts.limiter, subject)

    settings_router = _settings_router(parts, signed_in, limits)
    subscriptions_router = _subscriptions_router(parts, signed_in, limits)
    return settings_router, subscriptions_router


def _limits(
    limiter: RateLimiter, subject: RateLimitSubject
) -> dict[RateLimit, list[params.Depends]]:
    return {
        limit: [Depends(rate_limited(limiter, limit, subject))]
        for limit in (
            SETTINGS_LIMIT,
            SUBSCRIBE_LIMIT,
            SUBSCRIBE_ADDRESS_LIMIT,
            UNSUBSCRIBE_LIMIT,
            TEST_LIMIT,
        )
    }


def _settings_router(
    parts: PersonParts,
    signed_in: Callable[..., Awaitable[Principal]],
    limits: dict[RateLimit, list[params.Depends]],
) -> APIRouter:
    router = APIRouter(prefix="/v1/notifications", tags=["notifications"])
    person = Annotated[Principal, Depends(signed_in)]

    @router.get("/settings")
    async def read_settings(principal: person) -> PushSettingsOut:
        """Switches, registered devices and whether this server can send pushes."""
        return await _settings(parts, principal)

    @router.patch("/settings", dependencies=limits[SETTINGS_LIMIT])
    async def change_settings(principal: person, body: PushPreferencesPatch) -> PushPreferencesOut:
        """Change the switches; the answer is all of them as saved."""
        saved = await parts.preferences.change(principal, changes_of(body))
        return preferences_out(saved)

    return router


def _subscriptions_router(
    parts: PersonParts,
    signed_in: Callable[..., Awaitable[Principal]],
    limits: dict[RateLimit, list[params.Depends]],
) -> APIRouter:
    router = APIRouter(prefix="/v1/notifications", tags=["notifications"])
    person = Annotated[Principal, Depends(signed_in)]

    @router.post(
        "/subscriptions",
        status_code=HTTPStatus.CREATED,
        dependencies=[
            *limits[SUBSCRIBE_LIMIT],
            Depends(rate_limited(parts.limiter, SUBSCRIBE_ADDRESS_LIMIT)),
        ],
    )
    async def register_subscription(
        principal: person, body: PushSubscriptionIn
    ) -> PushSubscriptionOut:
        """Bind this browser's PushSubscription to the person."""
        if not parts.push_enabled:
            _not_configured()
        draft = PushSubscriptionDraft(
            endpoint=body.endpoint,
            p256dh=body.keys.p256dh,
            auth=body.keys.auth,
            device_name=body.device_name or "",
        )
        return subscription_out(await parts.subscriptions.register(principal, draft))

    @router.delete("/subscriptions/{subscription_id}", status_code=HTTPStatus.NO_CONTENT)
    async def remove_subscription(subscription_id: UUID, principal: person) -> Response:
        """Forget one registered device of the person."""
        await parts.subscriptions.remove(principal, subscription_id)
        return Response(status_code=HTTPStatus.NO_CONTENT)

    @router.post(
        "/unsubscribe",
        status_code=HTTPStatus.NO_CONTENT,
        dependencies=limits[UNSUBSCRIBE_LIMIT],
    )
    async def unregister_endpoint(principal: person, body: UnsubscribeIn) -> Response:
        """Forget the browser endpoint on sign-out; unknown endpoints are a no-op."""
        await parts.subscriptions.unregister(principal, body.endpoint)
        return Response(status_code=HTTPStatus.NO_CONTENT)

    @router.post("/test", dependencies=limits[TEST_LIMIT])
    async def send_test(principal: person) -> TestPushOut:
        """Queue one test push for the person's active devices."""
        if not parts.push_enabled:
            _not_configured()
        language = await _language(principal, parts.transactions, parts.ports)
        queued = await parts.queue.enqueue_for_principal(principal, push_test_message(language))
        return TestPushOut(queued=queued)

    return router


async def _settings(parts: PersonParts, principal: Principal) -> PushSettingsOut:
    found = NotificationSettingsView(
        push_enabled=parts.push_enabled,
        vapid_public_key=parts.vapid_public_key if parts.push_enabled else None,
        preferences=await parts.preferences.read(principal.scope()),
        subscriptions=await parts.subscriptions.list(principal),
    )
    return PushSettingsOut(
        push_enabled=found.push_enabled,
        vapid_public_key=found.vapid_public_key,
        preferences=preferences_out(found.preferences),
        subscriptions=[subscription_out(item) for item in found.subscriptions],
    )


async def _language(
    principal: Principal, transactions: Transactions, ports: PortDirectory
) -> str | None:
    async with transactions.begin(principal.scope(), read_only=True) as session:
        profile = await ports.get(ACCOUNT_PROFILE_READER).profile(session, principal.user_id)
        return None if profile is None else profile.language


def _not_configured() -> NoReturn:
    raise AppError("push_not_configured", HTTPStatus.SERVICE_UNAVAILABLE)
