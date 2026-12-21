"""Short links through clck.ru's REST endpoint; a failure falls back to the full URL.

Slices that hand out shareable links (file shares, invoice links) take a `Shortener` by
injection. The full URL is never logged: it carries the link's secret token.
"""

from typing import Final, Protocol

import httpx
import structlog

log = structlog.stdlib.get_logger(__name__)
CLCK_ENDPOINT: Final = "https://clck.ru/--"
# Ссылку ждут в ответе на нажатие: дольше трёх секунд сокращение того не стоит.
TIMEOUT_SECONDS: Final = 3.0


class Shortener(Protocol):
    """The one operation a share flow needs from a short-link provider."""

    async def shorten(self, url: str) -> str | None:
        """A short URL, or None when the provider is unavailable."""
        ...


class ClckShortener:
    """clck.ru's `GET /--?url=...` endpoint."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        # Транспорт подменяют только тесты; в работе — обычная сеть httpx.
        self._transport = transport

    async def shorten(self, url: str) -> str | None:
        """The short form of the URL; None when clck.ru fails or answers nonsense."""
        try:
            async with httpx.AsyncClient(
                timeout=TIMEOUT_SECONDS, transport=self._transport
            ) as client:
                answer = await client.get(CLCK_ENDPOINT, params={"url": url})
        except httpx.HTTPError as error:
            log.warning("clck.ru не ответил, отдаём полную ссылку", error=type(error).__name__)
            return None
        short = answer.text.strip()
        if answer.status_code == httpx.codes.OK and short.startswith("https://"):
            return short
        log.warning("clck.ru вернул не ссылку, отдаём полную", status=answer.status_code)
        return None
