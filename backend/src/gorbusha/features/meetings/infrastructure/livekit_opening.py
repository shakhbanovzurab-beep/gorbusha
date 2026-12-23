"""The SFU's client opened from the settings for the process's life."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

import aiohttp
import structlog
from livekit.api.livekit_api import LiveKitAPI

from gorbusha.features.meetings.domain.video_server import VideoServer
from gorbusha.features.meetings.infrastructure.livekit_metrics import LiveKitMetrics
from gorbusha.features.meetings.infrastructure.livekit_server import LiveKitServer
from gorbusha.features.meetings.infrastructure.unconfigured_server import UnconfiguredVideoServer
from gorbusha.features.meetings.settings import LiveKitSettings

log = structlog.stdlib.get_logger(__name__)

CALL_TIMEOUT: Final = aiohttp.ClientTimeout(total=5)


@asynccontextmanager
async def open_video_server(
    settings: LiveKitSettings, metrics: LiveKitMetrics
) -> AsyncIterator[VideoServer]:
    """The SFU for the process's life: its HTTP session is closed when the process stops."""
    if not settings.configured:
        log.info("LiveKit не настроен: звонки отвечают 503 video_unavailable")
        yield UnconfiguredVideoServer()
        return
    secret = settings.livekit_api_secret
    client = LiveKitAPI(
        str(settings.livekit_api_url).rstrip("/"),
        settings.livekit_api_key,
        secret.get_secret_value() if secret is not None else None,
        timeout=CALL_TIMEOUT,
        failover=False,
    )
    try:
        yield LiveKitServer(client, settings, metrics)
    finally:
        await client.aclose()
