"""The whiteboards slice as composition sees it (G8.13)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from gorbusha.core.account_data.handlers import ACCOUNT_DATA_HANDLERS
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.features.whiteboards.application.account_data import (
    ACCOUNT_DATA,
    WhiteboardsAccountData,
)
from gorbusha.features.whiteboards.application.boards import Whiteboards
from gorbusha.features.whiteboards.channels.agent_board_specs import (
    DELETE_BOARD,
    DELETE_ELEMENT,
    DRAW,
    EDIT_ELEMENT,
    RENAME_BOARD,
)
from gorbusha.features.whiteboards.channels.agent_board_writes import BoardWrites
from gorbusha.features.whiteboards.channels.agent_draw import DiagramWrites
from gorbusha.features.whiteboards.channels.agent_effects import BoardEffects
from gorbusha.features.whiteboards.channels.agent_element_writes import ElementWrites
from gorbusha.features.whiteboards.channels.agent_tools import BOARDS_TOOLS, whiteboard_tools
from gorbusha.features.whiteboards.channels.http.boards import build_whiteboards_router
from gorbusha.features.whiteboards.channels.live import SessionParts, WhiteboardSessions
from gorbusha.features.whiteboards.channels.ws import build_whiteboards_ws_router
from gorbusha.features.whiteboards.infrastructure.records import Scene, Whiteboard


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """The board routes and their live socket."""
    boards = Whiteboards(services.transactions)
    sessions = WhiteboardSessions(
        SessionParts(services.transactions, services.ports, boards, services.valkey)
    )
    items = ActionItems(services.effects, services.outbox)
    effects = BoardEffects(services.transactions, boards, items, services.ports)
    yield FeatureParts(
        http_routers=(build_whiteboards_router(boards, services.transactions, services.ports),),
        ws_routers=(build_whiteboards_ws_router(services.sockets, sessions),),
        agent_tools=(
            *whiteboard_tools(boards, services.transactions, services.ports),
            *DiagramWrites(effects).bound(),
            *BoardWrites(effects).bound(),
            *ElementWrites(effects).bound(),
        ),
        provides=(ACCOUNT_DATA_HANDLERS.bind(WhiteboardsAccountData(services.transactions)),),
    )


WHITEBOARDS: Final = FeatureModule(
    name="whiteboards",
    build=build,
    models=(Whiteboard, Scene),
    account_data=(ACCOUNT_DATA,),
    agent_tools=(
        *BOARDS_TOOLS,
        DRAW,
        RENAME_BOARD,
        DELETE_BOARD,
        EDIT_ELEMENT,
        DELETE_ELEMENT,
    ),
)
