"""What a browser needs before a call: the relay's addresses (`/v1/calls/ice-servers`, ADR 0112)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.meetings.contracts.relay_servers import RELAY_SERVERS
from gorbusha.features.messaging.channels.http.access import MessagingAccess, require_member


class IceServerOut(BaseModel):
    """One entry of `RTCConfiguration.iceServers`."""

    urls: list[str]
    username: str | None = None
    credential: str | None = None


class IceServersOut(BaseModel):
    """The relay's servers and how long their credential opens new allocations."""

    ice_servers: list[IceServerOut]
    expires_in: int


def build_calls_router(transactions: Transactions, ports: PortDirectory) -> APIRouter:
    """The relay access of the messenger's calls."""
    router = APIRouter(prefix="/v1/calls", tags=["messaging"])
    dependency = require_member(transactions, ports)

    @router.get("/ice-servers")
    async def ice_servers(
        access: Annotated[MessagingAccess, Depends(dependency)], response: Response
    ) -> IceServersOut:
        """STUN and TURN for the next call; empty when the platform runs no relay."""
        response.headers["Cache-Control"] = "no-store"
        granted = ports.get(RELAY_SERVERS).issue(access.user_id)
        if granted is None:
            return IceServersOut(ice_servers=[], expires_in=0)
        relay = IceServerOut(
            urls=list(granted.turn_urls),
            username=granted.username,
            credential=granted.credential,
        )
        return IceServersOut(
            ice_servers=[IceServerOut(urls=list(granted.stun_urls)), relay],
            expires_in=granted.expires_in,
        )

    return router
