"""The intake's memory of model answers, in the platform's LRU cache.

A sheet with the same structure, or the same batch of lines, gets the same answer without a
second paid call: the key is a fingerprint of what the model was shown and of the prompt's
version. The cache is never a source of truth; an unavailable cache is a miss and the model
is asked again.
"""

import json
from datetime import timedelta
from typing import Any, Final

import structlog

from gorbusha.core.cache.port import Cache, CacheKey

log = structlog.stdlib.get_logger(__name__)
# Форма значений — в имени пространства: новая форма — новое пространство (CacheKey).
NAMESPACES: Final = {"mappings": "price_intake.mapping.v3", "text": "price_intake.text.v3"}
TTL: Final = timedelta(days=90)


class IntakeCache:
    """One JSON object per fingerprint in a namespace of the intake."""

    def __init__(self, cache: Cache | None) -> None:
        self._cache = cache

    async def read(self, namespace: str, key: str) -> dict[str, Any] | None:
        """A cached object, or None when it is absent, damaged or the cache is away."""
        if self._cache is None:
            return None
        raw = await self._cache.get(CacheKey(NAMESPACES[namespace], key))
        if raw is None:
            return None
        try:
            payload = json.loads(raw)
        except ValueError:
            return None
        return payload if isinstance(payload, dict) else None

    async def write(self, namespace: str, key: str, payload: dict[str, Any]) -> None:
        """Keep an object for later imports; a failure only costs a later call."""
        if self._cache is None:
            return
        body = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
        await self._cache.set(CacheKey(NAMESPACES[namespace], key), body.encode(), TTL)
