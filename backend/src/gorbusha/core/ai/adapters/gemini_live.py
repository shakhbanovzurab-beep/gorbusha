"""Google Gemini Live: simultaneous translation and the voice assistant (ADR 0043).

The google-genai package takes about 20 MB of code, and every process of the backend composes the
AI port, while only the ones that hold a live conversation ever call Google. The package and its
client are therefore opened by the first session, off the event loop.
"""

import asyncio
import ssl
from typing import TYPE_CHECKING, Final

from gorbusha.core.ai.calls import ModelRef
from gorbusha.core.ai.requests import NativeTranslationSetup, VoiceSetup

if TYPE_CHECKING:
    from google import genai

    from gorbusha.core.ai.adapters.gemini_session import GeminiSession

GEMINI_API: Final = "https://generativelanguage.googleapis.com"


class GeminiLive:
    """Opens Live sessions with Google's models."""

    def __init__(
        self, api_key: str, base_url: str = GEMINI_API, tls: ssl.SSLContext | None = None
    ) -> None:
        self._api_key = api_key
        self._base_url = base_url
        self._tls = tls
        self._client: genai.Client | None = None
        self._opening = asyncio.Lock()

    async def connect(
        self, model: ModelRef, setup: NativeTranslationSetup | VoiceSetup
    ) -> GeminiSession:
        """A session the provider accepted."""
        async with self._opening:
            if self._client is None:
                self._client = await asyncio.to_thread(self._opened)
        from gorbusha.core.ai.adapters.gemini_session import (  # noqa: PLC0415 — уже загружен выше, в потоке
            open_session,
        )

        return await open_session(self._client, model, setup)

    async def aclose(self) -> None:
        """Close the client, when a session ever opened it."""
        client, self._client = self._client, None
        if client is not None:
            await client.aio.aclose()
            client.close()

    def _opened(self) -> genai.Client:
        from gorbusha.core.ai.adapters.gemini_session import (  # noqa: PLC0415 — google-genai грузится с первой сессией
            gemini_client,
        )

        return gemini_client(self._api_key, self._base_url, self._tls)
