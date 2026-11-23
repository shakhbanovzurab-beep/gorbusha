"""The messaging slice as composition sees it (G4.1: conversations and messages)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.features.messaging.infrastructure.records import MESSAGING_MODELS


@asynccontextmanager
async def build(_services: CoreServices) -> AsyncIterator[FeatureParts]:
    """Routes, attachments and sockets arrive in the following steps."""
    yield FeatureParts()


MESSAGING: Final = FeatureModule(name="messaging", build=build, models=MESSAGING_MODELS)
