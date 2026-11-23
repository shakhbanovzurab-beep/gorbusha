"""The orders slice as composition sees it (G2.1: tables and the state machine)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from gorbusha.core.account_data.handlers import ACCOUNT_DATA_HANDLERS
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.features.orders.application.account_data import (
    ORDERS_ACCOUNT_DATA,
    OrdersAccountData,
)
from gorbusha.features.orders.infrastructure.records import ORDERS_MODELS


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """The slice has no routes or tasks yet; step 2 adds the draft API."""
    yield FeatureParts(
        provides=(ACCOUNT_DATA_HANDLERS.bind(OrdersAccountData(services.transactions)),)
    )


ORDERS: Final = FeatureModule(
    name="orders",
    build=build,
    models=ORDERS_MODELS,
    account_data=(ORDERS_ACCOUNT_DATA,),
)
