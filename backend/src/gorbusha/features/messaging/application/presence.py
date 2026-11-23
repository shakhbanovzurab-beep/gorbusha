"""Who is online: a Valkey key per account with a TTL (G4.5).

The socket keeps the key alive; a disconnect removes it, and the TTL covers a process that
dies without saying goodbye. Reads never fail a request: an outage reports nobody online.
"""

from collections.abc import Collection
from contextlib import suppress
from typing import Protocol
from uuid import UUID

from redis.asyncio import Redis
from redis.exceptions import RedisError

from gorbusha.core.kv.keys import build_key

ONLINE_TTL_SECONDS = 90


class PresenceReader(Protocol):
    """The online flags of counterpart accounts."""

    async def online(self, org_id: UUID, other_ids: Collection[UUID]) -> dict[UUID, bool]:
        """Which of `other_ids` have at least one socket open."""
        ...


class Presence:
    """Reads and keeps the online key of an account."""

    def __init__(self, valkey: Redis) -> None:
        self._valkey = valkey

    async def online(self, org_id: UUID, other_ids: Collection[UUID]) -> dict[UUID, bool]:
        del org_id
        if not other_ids:
            return {}
        keys = {other: build_key("messaging", "online", str(other)) for other in other_ids}
        try:
            values = await self._valkey.mget(list(keys.values()))
        except RedisError, TimeoutError, OSError:
            return dict.fromkeys(other_ids, False)
        return {other: bool(values[index] is not None) for index, other in enumerate(keys)}

    async def joined(self, org_id: UUID, user_id: UUID) -> bool:
        """A socket opened: count it and refresh the account's key."""
        key = build_key("messaging", "online", str(org_id))
        try:
            count = await self._valkey.incr(key)
            await self._valkey.expire(key, ONLINE_TTL_SECONDS)
        except RedisError, TimeoutError, OSError:
            return False
        del user_id
        return count == 1

    async def touched(self, org_id: UUID) -> None:
        """A live socket refreshed the account's key."""
        with suppress(RedisError, TimeoutError, OSError):
            await self._valkey.expire(
                build_key("messaging", "online", str(org_id)), ONLINE_TTL_SECONDS
            )

    async def left(self, org_id: UUID) -> bool:
        """A socket closed: the account goes offline when the last one leaves."""
        key = build_key("messaging", "online", str(org_id))
        try:
            count = await self._valkey.decr(key)
            if count <= 0:
                await self._valkey.delete(key)
            return count <= 0
        except RedisError, TimeoutError, OSError:
            return False
