"""Whether Jev's endpoint keeps nothing, as last checked (ADR 0069 DL-D1, plan §1.4).

Jev reads a person's text under Leo's consent only while every endpoint of the model in force
(the operator's choice, else the pinned fallback) is on OpenRouter's zero-data-retention list.
Each model has its own status, so a newly chosen model is judged by its own endpoints. A
daily task reads the list and keeps the answer in Valkey for three days; each deciding
process reads it at most once a minute.
Anything but a fresh "yes" — an endpoint off the list, a status older than three days, a
Valkey that does not answer — is "no", and every point runs its rule (`not_zdr`).
"""

import time
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Final

import structlog
from prometheus_client import CollectorRegistry, Gauge
from redis.asyncio import Redis

from gorbusha.core.kv.connection import REDIS_FAILURES
from gorbusha.core.kv.keys import build_key

KEPT_FOR: Final = timedelta(days=3)
FRESH_FOR: Final = timedelta(seconds=60)
YES: Final = b"1"
log = structlog.stdlib.get_logger(__name__)


def status_key(model: str) -> str:
    """The Valkey key of a model's zero-retention status."""
    return build_key("decisions", "zero_retention", model.replace("/", "."))


class ProviderTerms:
    """The zero-retention status of the model in force, kept three days, read once a minute."""

    def __init__(
        self,
        valkey: Redis,
        model: Callable[[], Awaitable[str]],
        registry: CollectorRegistry,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._valkey = valkey
        self._model = model
        self._clock = clock
        self._known: tuple[str, float, bool] | None = None
        self._gauge = Gauge(
            "gorbusha_decision_zero_retention",
            "1 — все эндпоинты закреплённой модели Jev в списке нулевого хранения OpenRouter",
            registry=registry,
        )

    async def zero_retention(self) -> bool:
        """Whether Jev may read text now."""
        now = self._clock()
        model = await self._model()
        known = self._known
        if known is not None and known[0] == model and now - known[1] < FRESH_FOR.total_seconds():
            return known[2]
        try:
            kept = await self._valkey.get(status_key(model)) == YES
        except REDIS_FAILURES:
            kept = False
            log.warning("Статус нулевого хранения Jev не прочитан: решают правила")
        self._known = (model, now, kept)
        self._gauge.set(1 if kept else 0)
        return kept

    async def record(self, model: str, *, keeps_nothing: bool) -> None:
        """Keep the model's answer for three days."""
        value = YES if keeps_nothing else b"0"
        await self._valkey.set(status_key(model), value, ex=int(KEPT_FOR.total_seconds()))
        self._known = None
