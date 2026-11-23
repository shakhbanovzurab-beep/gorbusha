"""One-use WebSocket tickets, in Valkey for a minute (G4.4).

The cabinet asks for a ticket with its bearer token, connects with the ticket once and is
gone from Valkey. The ticket is stored under the digest of its value, so a key dump names no
usable ticket. The access token itself is the value, and identity checks it at `hello`, so a
session revoked between the issue and the use is still refused.
"""

import hashlib
import secrets
from typing import Final

from redis.asyncio import Redis
from redis.exceptions import RedisError

from gorbusha.core.kv.keys import build_key

TICKET_TTL: Final = 60
TICKET_BYTES: Final = 32


class Tickets:
    """Issues and consumes the gateway's one-use tickets."""

    def __init__(self, valkey: Redis) -> None:
        self._valkey = valkey

    async def issue(self, access_token: str) -> str:
        """A fresh ticket for this access token."""
        ticket = secrets.token_urlsafe(TICKET_BYTES)
        try:
            await self._valkey.set(_key(ticket), access_token, ex=TICKET_TTL, nx=True)
        except (RedisError, TimeoutError, OSError) as error:
            raise TicketUnavailableError from error
        return ticket

    async def consume(self, ticket: str) -> str | None:
        """The access token of a live ticket; the ticket is gone afterwards."""
        try:
            value = await self._valkey.getdel(_key(ticket))
        except RedisError, TimeoutError, OSError:
            return None
        if value is None:
            return None
        return value.decode() if isinstance(value, bytes) else str(value)


class TicketUnavailableError(Exception):
    """Valkey did not take the ticket; the route answers 503 `ticket_unavailable`."""


def _key(ticket: str) -> str:
    digest = hashlib.sha256(ticket.encode()).hexdigest()
    return build_key("messaging", "ticket", digest)
