"""The api_access slice as composition sees it (G5.1: keys and scopes)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.features.api_access.application.keys import ApiKeys
from gorbusha.features.api_access.channels.http.keys import build_keys_router
from gorbusha.features.api_access.infrastructure.records import API_ACCESS_MODELS


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """Keys first; the open API, logs, webhooks and the bot follow."""
    yield FeatureParts(
        http_routers=(
            build_keys_router(
                ApiKeys(services.transactions), services.transactions, services.ports
            ),
        ),
    )


API_ACCESS: Final = FeatureModule(name="api_access", build=build, models=API_ACCESS_MODELS)
