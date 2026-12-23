"""The api_access slice as composition sees it (G5.1: keys and scopes)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

import httpx

from gorbusha.core.crypto.key_ring import EncryptionKeyMissingError, FernetKeyRing
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.features.api_access.application.authentication import ApiKeyAuthenticator
from gorbusha.features.api_access.application.deliveries import DeliveryParts, WebhookDeliveries
from gorbusha.features.api_access.application.keys import ApiKeys
from gorbusha.features.api_access.application.logs import ApiLogs
from gorbusha.features.api_access.application.playground import Playground
from gorbusha.features.api_access.application.telegram import Telegram
from gorbusha.features.api_access.application.telegram_commands import TelegramCommands
from gorbusha.features.api_access.application.telegram_inbox import TelegramInbox
from gorbusha.features.api_access.application.telegram_sender import TelegramParts
from gorbusha.features.api_access.application.webhook_events import WebhookEvents
from gorbusha.features.api_access.application.webhooks import Webhooks
from gorbusha.features.api_access.channels.http.keys import build_keys_router
from gorbusha.features.api_access.channels.http.logs import build_logs_router
from gorbusha.features.api_access.channels.http.open_access import OpenGuard
from gorbusha.features.api_access.channels.http.open_reads import (
    build_open_catalog_router,
    build_open_orders_router,
    build_open_prices_router,
    build_open_sales_router,
    build_open_stores_router,
)
from gorbusha.features.api_access.channels.http.open_writes import (
    build_open_order_writes,
    build_open_price_writes,
    build_open_sale_writes,
)
from gorbusha.features.api_access.channels.http.playground import build_playground_router
from gorbusha.features.api_access.channels.http.telegram import (
    build_telegram_router,
    build_telegram_webhook_router,
)
from gorbusha.features.api_access.channels.http.webhooks import build_webhooks_router
from gorbusha.features.api_access.channels.tasks import DUE_SOURCES, task_handlers
from gorbusha.features.api_access.infrastructure.records import API_ACCESS_MODELS
from gorbusha.features.api_access.infrastructure.secrets import SecretBox
from gorbusha.features.api_access.infrastructure.ssrf import WebhookGuard, webhook_client
from gorbusha.features.api_access.infrastructure.telegram import TelegramHttp
from gorbusha.features.catalog.contracts.open import OPEN_CATALOG
from gorbusha.features.orders.contracts.open import OPEN_ORDERS
from gorbusha.features.sales.contracts.open import OPEN_SALES
from gorbusha.features.shop_bot.contracts.bot import BOT_SENDER, SHOP_BOT


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """Keys first; the open API, logs, webhooks and the bot follow."""
    authenticator = ApiKeyAuthenticator(services.transactions, services.ports)
    logs = ApiLogs(services.transactions)
    guard = OpenGuard(authenticator, logs, services.rate_limiter)
    ring = _ring(services)
    secrets = SecretBox(ring)
    webhooks = Webhooks(services.transactions, WebhookGuard(), secrets)
    events = WebhookEvents(services.ports)
    playground = Playground(services.transactions, services.ports, logs)
    commands = TelegramCommands(services.ports)
    async with (
        webhook_client() as webhook_http,
        httpx.AsyncClient(timeout=httpx.Timeout(10.0), follow_redirects=False) as client,
    ):
        deliveries = WebhookDeliveries(
            DeliveryParts(
                services.transactions, WebhookGuard(), secrets, webhook_http, services.tasks
            )
        )
        telegram = Telegram(
            TelegramParts(
                services.transactions,
                TelegramHttp(client),
                secrets,
                commands,
                str(services.settings.email.public_base_url),
                services.ports,
                TelegramInbox(services.transactions, services.effects, services.locks),
            )
        )
        yield FeatureParts(
            http_routers=(
                build_keys_router(
                    ApiKeys(services.transactions), services.transactions, services.ports
                ),
                build_logs_router(logs, services.transactions, services.ports),
                build_open_catalog_router(guard, services.ports),
                build_open_prices_router(guard, services.ports),
                build_open_stores_router(guard, services.ports),
                build_open_orders_router(guard, services.ports),
                build_open_sales_router(guard, services.ports),
                build_open_price_writes(guard, services.ports),
                build_open_order_writes(guard, services.ports, services.transactions),
                build_open_sale_writes(guard, services.ports),
                build_webhooks_router(webhooks, services.transactions, services.ports),
                build_telegram_router(telegram, services.transactions, services.ports),
                build_playground_router(playground, services.transactions, services.ports),
                build_telegram_webhook_router(telegram, services.rate_limiter),
            ),
            subscriptions=events.subscriptions(),
            task_handlers=task_handlers(deliveries, telegram),
            due_sources=DUE_SOURCES,
            provides=(BOT_SENDER.bind(telegram.sender),),
        )


def _ring(services: CoreServices) -> FernetKeyRing | None:
    try:
        return FernetKeyRing.from_settings(services.settings.crypto)
    except EncryptionKeyMissingError:
        return None


API_ACCESS: Final = FeatureModule(
    name="api_access",
    build=build,
    models=API_ACCESS_MODELS,
    requires=(OPEN_CATALOG, OPEN_ORDERS, OPEN_SALES, SHOP_BOT),
)
