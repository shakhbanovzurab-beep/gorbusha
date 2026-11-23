"""The api_access slice as composition sees it (G5.1: keys and scopes)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.features.api_access.application.authentication import ApiKeyAuthenticator
from gorbusha.features.api_access.application.keys import ApiKeys
from gorbusha.features.api_access.application.logs import ApiLogs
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
from gorbusha.features.api_access.infrastructure.records import API_ACCESS_MODELS
from gorbusha.features.catalog.contracts.open import OPEN_CATALOG
from gorbusha.features.orders.contracts.open import OPEN_ORDERS
from gorbusha.features.sales.contracts.open import OPEN_SALES


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """Keys first; the open API, logs, webhooks and the bot follow."""
    authenticator = ApiKeyAuthenticator(services.transactions, services.ports)
    logs = ApiLogs(services.transactions)
    guard = OpenGuard(authenticator, logs, services.rate_limiter)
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
        ),
    )


API_ACCESS: Final = FeatureModule(
    name="api_access",
    build=build,
    models=API_ACCESS_MODELS,
    requires=(OPEN_CATALOG, OPEN_ORDERS, OPEN_SALES),
)
