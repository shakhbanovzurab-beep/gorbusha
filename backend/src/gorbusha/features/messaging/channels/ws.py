"""`WS /v1/ws/messaging` on the gateway (G4.4)."""

from fastapi import APIRouter, WebSocket

from gorbusha.core.web.sockets import SocketGateway
from gorbusha.features.messaging.channels.ws_session import (
    ROUTE,
    MessagingSessions,
)


def build_ws_router(gateway: SocketGateway, sessions: MessagingSessions) -> APIRouter:
    """The messaging socket: origin, capacity, the end's code and the drain."""
    router = APIRouter()

    @router.websocket(ROUTE)
    async def messaging(websocket: WebSocket) -> None:
        await gateway.serve(websocket, ROUTE, sessions.serve)

    return router
