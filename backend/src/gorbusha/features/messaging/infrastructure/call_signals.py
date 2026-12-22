"""The caller's offer and candidates, kept while a call rings (ADR 0112).

A device that opens from a push connects after the invitation was published. It hears the
same frames from here. The list lives as long as the ringing and dies with the answer, so
the network addresses in it are not stored longer than the call needs them.
"""

import json
from contextlib import suppress
from typing import Any, Final
from uuid import UUID

from redis.asyncio import Redis
from redis.exceptions import RedisError

from gorbusha.core.kv.keys import build_key
from gorbusha.features.messaging.domain.calls import RING_FOR

MAX_FRAMES: Final = 64
FAILURES: Final = (RedisError, TimeoutError, OSError)


def _key(call_id: UUID) -> str:
    return build_key("messaging", "call", str(call_id))


class CallSignals:
    """Buffers the caller's frames of ringing calls."""

    def __init__(self, valkey: Redis) -> None:
        self._valkey = valkey

    async def open(self, call_id: UUID, invite: dict[str, Any]) -> None:
        """Start the buffer with the invitation."""
        with suppress(*FAILURES):
            async with self._valkey.pipeline(transaction=True) as pipeline:
                await pipeline.delete(_key(call_id))
                await pipeline.rpush(_key(call_id), json.dumps(invite))
                await pipeline.expire(_key(call_id), int(RING_FOR.total_seconds()))
                await pipeline.execute()

    async def add(self, call_id: UUID, frame: dict[str, Any]) -> None:
        """Keep a caller's candidate while the buffer is open; a closed one stays closed."""
        with suppress(*FAILURES):
            if await self._valkey.rpushx(_key(call_id), json.dumps(frame)) > MAX_FRAMES:
                await self._valkey.rpop(_key(call_id))

    async def frames(self, call_id: UUID) -> list[dict[str, Any]]:
        """The invitation and the candidates so far; empty when the call rings no more."""
        try:
            kept = await self._valkey.lrange(_key(call_id), 0, -1)
        except FAILURES:
            return []
        return [json.loads(item) for item in kept]

    async def close(self, call_id: UUID) -> None:
        """Forget the call's frames."""
        with suppress(*FAILURES):
            await self._valkey.delete(_key(call_id))
