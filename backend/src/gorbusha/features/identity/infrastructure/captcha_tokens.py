"""Turnstile tokens already presented: a token opens one sign-in, never two.

Cloudflare refuses a token it has verified once (`timeout-or-duplicate`), but two requests
with the same token can reach it at the same moment. The server claims the token's hash in
Valkey before it asks Cloudflare, so a second presentation is refused without a call. The
claim outlives the token's own five minutes. Without Valkey the claim fails, and so does the
captcha (fail closed): a replay must never pass because the store did not answer.
"""

import asyncio
import hashlib
from datetime import timedelta
from typing import Final

import structlog
from redis.asyncio import Redis

from gorbusha.core.kv.connection import REDIS_FAILURES
from gorbusha.core.kv.keys import build_key

# Токен Turnstile живёт 300 с; заявка держится дольше, чтобы его нельзя было предъявить снова.
CLAIM_LIFETIME: Final = timedelta(minutes=6)
DEADLINE: Final = timedelta(milliseconds=200)
log = structlog.stdlib.get_logger(__name__)


class SpentCaptchaTokens:
    """Claims a token once; the second claim of the same token fails."""

    def __init__(self, valkey: Redis) -> None:
        self._valkey = valkey

    async def claim(self, token: str) -> bool:
        """True for the first presentation of the token; False for a repeat or an outage."""
        digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
        key = build_key("identity", "captcha", "spent", digest)
        seconds = int(CLAIM_LIFETIME.total_seconds())
        try:
            async with asyncio.timeout(DEADLINE.total_seconds()):
                claimed = await self._valkey.set(key, b"1", nx=True, ex=seconds)
        except REDIS_FAILURES as error:
            log.warning("Токен капчи не отмечен: Valkey не ответил", error=type(error).__name__)
            return False
        if not claimed:
            log.warning("Токен капчи предъявлен повторно")
        return bool(claimed)
