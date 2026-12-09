"""Short links through clck.ru's REST endpoint; a failure falls back to the full URL."""

from typing import Protocol

import httpx


class Shortener(Protocol):
    """The one operation the share service needs from a short-link provider."""

    async def shorten(self, url: str) -> str | None:
        """A short URL, or None when the provider is unavailable."""
        ...


class ClckShortener:
    """clck.ru's `GET /--?url=...` endpoint."""

    async def shorten(self, url: str) -> str | None:
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                answer = await client.get("https://clck.ru/--", params={"url": url})
        except httpx.HTTPError:
            return None
        short = answer.text.strip()
        if answer.status_code == httpx.codes.OK and short.startswith(("https://", "http://")):
            return short
        return None
