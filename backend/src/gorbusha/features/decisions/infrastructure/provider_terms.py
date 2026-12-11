"""Whether Jev's endpoint keeps nothing, as last checked (ADR 0069 DL-D1, plan §1.4).

Jev reads a person's text under Leo's consent only through endpoints of the model in force
(the operator's choice, else the pinned fallback) that are on OpenRouter's zero-data-retention
list: every call names them in `provider.only`, without fallbacks (amended 2026-12-11). Each
model has its own status, the list of such endpoints, so a newly chosen model is judged by its
own. A daily task reads the list and keeps the answer in Valkey for three days; each deciding
process reads it at most once a minute. No endpoint — none on the list, a status older than
three days, a Valkey that does not answer — means every point runs its rule (`not_zdr`).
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
SEPARATOR: Final = ","
log = structlog.stdlib.get_logger(__name__)


def status_key(model: str) -> str:
    """The Valkey key of a model's zero-retention status."""
    return build_key("decisions", "zero_retention_endpoints", model.replace("/", "."))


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
        self._known: tuple[str, float, tuple[str, ...]] | None = None
        self._gauge = Gauge(
            "gorbusha_decision_zero_retention",
            "1 — у действующей модели решений есть эндпоинт с нулевым хранением OpenRouter",
            registry=registry,
        )

    async def zero_retention(self) -> bool:
        """Whether Jev may read text now: the model in force has an endpoint that keeps nothing."""
        return bool(await self.endpoints())

    async def endpoints(self) -> tuple[str, ...]:
        """The endpoints of the model in force that keep nothing; empty — none may be asked."""
        now = self._clock()
        model = await self._model()
        known = self._known
        if known is not None and known[0] == model and now - known[1] < FRESH_FOR.total_seconds():
            return known[2]
        try:
            raw = await self._valkey.get(status_key(model))
        except REDIS_FAILURES:
            raw = None
            log.warning("Статус нулевого хранения Jev не прочитан: решают правила")
        text = raw.decode() if isinstance(raw, bytes) else (raw or "")
        found = tuple(tag for tag in text.split(SEPARATOR) if tag)
        self._known = (model, now, found)
        self._gauge.set(1 if found else 0)
        return found

    async def record(self, model: str, endpoints: tuple[str, ...]) -> None:
        """Keep the model's endpoints that keep nothing for three days."""
        value = SEPARATOR.join(endpoints).encode()
        await self._valkey.set(status_key(model), value, ex=int(KEPT_FOR.total_seconds()))
        self._known = None
