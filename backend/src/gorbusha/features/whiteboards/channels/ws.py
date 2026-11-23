"""`WS /v1/whiteboards/{board_id}/live` on the gateway (G8.13)."""

from uuid import UUID

from fastapi import APIRouter, WebSocket

from gorbusha.core.web.sockets import SocketGateway
from gorbusha.features.whiteboards.channels.live import ROUTE, WhiteboardSessions


def build_whiteboards_ws_router(gateway: SocketGateway, sessions: WhiteboardSessions) -> APIRouter:
    """The board's live socket: origin, capacity and the end's code."""
    router = APIRouter()

    @router.websocket(ROUTE)
    async def live(websocket: WebSocket, board_id: UUID) -> None:
        await gateway.serve(websocket, ROUTE, sessions.handler(board_id))

    return router
