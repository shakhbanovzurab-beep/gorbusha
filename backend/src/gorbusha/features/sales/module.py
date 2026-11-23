"""The sales slice as composition sees it (G3.1: tables and the sale money)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.features.sales.infrastructure.records import SALES_MODELS


@asynccontextmanager
async def build(_services: CoreServices) -> AsyncIterator[FeatureParts]:
    """Routes and ingestion arrive in steps 2 and 3."""
    yield FeatureParts()


SALES: Final = FeatureModule(name="sales", build=build, models=SALES_MODELS)
