"""The notifications slice as composition sees it: push subscriptions and delivery."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from gorbusha.core.account_data.handlers import ACCOUNT_DATA_HANDLERS
from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.features.messaging.contracts.call_alerts import CALL_ALERTS
from gorbusha.features.notifications.application.account_data import (
    ACCOUNT_DATA,
    NotificationsAccountData,
)
from gorbusha.features.notifications.application.call_push import CallPush
from gorbusha.features.notifications.application.delivery import PushDelivery
from gorbusha.features.notifications.application.fanout import Fanout
from gorbusha.features.notifications.application.preferences import (
    NotificationPreferencesService,
)
from gorbusha.features.notifications.application.queue import PushQueue
from gorbusha.features.notifications.application.subscriptions import PushSubscriptions
from gorbusha.features.notifications.channels.http.admin import build_admin_router
from gorbusha.features.notifications.channels.http.person import PersonParts, build_person_router
from gorbusha.features.notifications.channels.subscriptions import (
    subscriptions as event_subscriptions,
)
from gorbusha.features.notifications.channels.tasks import (
    DUE_SOURCES,
    PERIODIC_JOBS,
    task_handlers,
)
from gorbusha.features.notifications.infrastructure.metrics import NotificationMetrics
from gorbusha.features.notifications.infrastructure.records import NOTIFICATION_MODELS
from gorbusha.features.notifications.infrastructure.sealing import PushSealer
from gorbusha.features.notifications.infrastructure.webpush import WebPushSender
from gorbusha.features.notifications.settings import (
    NotificationsSettings,
    notifications_vapid_configured,
)


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """Build the routes, queue tasks, event consumers and the account-data handler."""
    settings = services.settings.features.get(NotificationsSettings)
    crypto = services.settings.crypto
    ring = FernetKeyRing.from_settings(crypto) if crypto.fernet_key is not None else None
    sealer = PushSealer(ring)
    private = settings.vapid_private_key
    available = settings.configured and sealer.ready
    gateway = (
        WebPushSender(private, settings.vapid_subject)
        if available and private is not None
        else None
    )
    metrics = NotificationMetrics(services.registry)
    transactions = services.transactions
    preferences = NotificationPreferencesService(transactions)
    subscriptions = PushSubscriptions(transactions, sealer)
    queue = PushQueue(transactions)
    delivery = PushDelivery(transactions, sealer, gateway, metrics)
    fanout = Fanout(transactions, services.ports, queue)
    calls = CallPush(services.tasks, fanout)
    yield FeatureParts(
        http_routers=(
            *build_person_router(
                PersonParts(
                    preferences,
                    subscriptions,
                    queue,
                    transactions,
                    services.ports,
                    services.rate_limiter,
                    available,
                    settings.vapid_public_key if available else None,
                )
            ),
            build_admin_router(
                queue, services.ports, services.rate_limiter, push_enabled=available
            ),
        ),
        task_handlers=task_handlers(delivery, fanout, calls, services.tasks),
        subscriptions=event_subscriptions(queue, services.tasks, services.ports),
        due_sources=DUE_SOURCES,
        periodic_jobs=PERIODIC_JOBS,
        provides=(
            ACCOUNT_DATA_HANDLERS.bind(NotificationsAccountData(transactions)),
            CALL_ALERTS.bind(calls),
        ),
    )


NOTIFICATIONS: Final = FeatureModule(
    name="notifications",
    build=build,
    models=NOTIFICATION_MODELS,
    settings=(NotificationsSettings,),
    production_checks=(notifications_vapid_configured,),
    account_data=(ACCOUNT_DATA,),
)
