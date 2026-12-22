"""STUN and TURN of the platform for calls that do not go through a meeting room (ADR 0112).

The messenger's one-to-one calls run directly between two browsers. Behind a strict NAT or a
network that blocks UDP they need a relay, and the platform already runs one: LiveKit's TURN,
which meetings owns. The port hands out a credential that lives an hour and names no person.
"""

from dataclasses import dataclass
from typing import Final, Protocol
from uuid import UUID

from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class RelayAccess:
    """Addresses for `RTCPeerConnection` and the short-lived credential of the relay."""

    stun_urls: tuple[str, ...]
    turn_urls: tuple[str, ...]
    username: str
    credential: str
    expires_in: int


class RelayServers(Protocol):
    """Issues access to the platform's relay."""

    def issue(self, user_id: UUID) -> RelayAccess | None:
        """Access for this person's next calls; None when no relay is configured."""
        ...


RELAY_SERVERS: Final = PortKey[RelayServers]("meetings.relay_servers")
