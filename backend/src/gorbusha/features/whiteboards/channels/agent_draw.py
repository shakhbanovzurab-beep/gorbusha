"""Leo's `whiteboards.draw`: blocks and arrows on a board, after the person approves (G8.13).

The model names boxes and links; the server lays them out when coordinates are missing,
turns them into Excalidraw elements and appends them to the board's scene. The write goes
through the Action Gateway: the card names the board and counts what will be added.
"""

from datetime import UTC, datetime

from pydantic import JsonValue, TypeAdapter
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.agent_tools.bindings import AgentTool, WriteTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import (
    PlannedEffect,
    Preview,
    ToolError,
    ToolErrorCode,
    ToolResult,
)
from gorbusha.features.whiteboards.application.boards import Access
from gorbusha.features.whiteboards.channels import agent_previews as words
from gorbusha.features.whiteboards.channels.agent_board_specs import (
    DRAW,
    DrawArgs,
    DrawEdge,
    DrawNode,
    DrawOutput,
)
from gorbusha.features.whiteboards.channels.agent_diagram import diagram_elements
from gorbusha.features.whiteboards.channels.agent_effects import (
    BoardEffects,
    EffectCall,
    board_of,
    locked_scene,
    planned,
    redraw,
)
from gorbusha.features.whiteboards.infrastructure.records import Scene, Whiteboard

NODES = TypeAdapter(list[DrawNode])
EDGES = TypeAdapter(list[DrawEdge])


def _count(value: JsonValue | None) -> int:
    return len(value) if isinstance(value, list) else 0


class DiagramWrites:
    """Plans, previews and executes adding a diagram to a board."""

    def __init__(self, effects: BoardEffects) -> None:
        self._effects = effects

    def bound(self) -> tuple[AgentTool, ...]:
        """The tool bound to its handlers."""
        return (WriteTool(DRAW, self.plan, self.preview, self.execute),)

    async def plan(self, arguments: DrawArgs, context: ToolContext) -> PlannedEffect | ToolError:
        """Check the links name the boxes, and find the board's account."""
        access = await self._effects.access(context, arguments.board_id)
        if access is None:
            return ToolError(ToolErrorCode.FORBIDDEN)
        known = {node.id for node in arguments.nodes}
        if len(known) != len(arguments.nodes):
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "nodes"})
        if any(edge.source not in known or edge.target not in known for edge in arguments.edges):
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "edges"})
        data = arguments.model_dump(mode="json", include={"nodes", "edges"})
        return planned(access, arguments.board_id, data)

    async def preview(self, effect: PlannedEffect, context: ToolContext) -> Preview:
        """The card: the board's title and how much will be added."""
        return Preview(
            words.DRAW.key,
            {
                "name": await self._effects.title(context, board_of(effect)),
                "nodes": _count(effect.data.get("nodes")),
                "edges": _count(effect.data.get("edges")),
            },
        )

    async def execute(
        self, effect: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[DrawOutput]:
        """Append the diagram to the board's scene."""
        nodes = NODES.validate_python(effect.data.get("nodes") or [])
        edges = EDGES.validate_python(effect.data.get("edges") or [])
        added = diagram_elements(nodes, edges)

        async def append(session: AsyncSession, access: Access, board: Whiteboard) -> DrawOutput:
            scene = await locked_scene(session, board.id)
            if scene is None:
                scene = Scene(
                    whiteboard_id=board.id,
                    user_id=access.user_id,
                    org_id=access.account_id,
                    version=1,
                    elements=added,
                    files={},
                    updated_by=access.user_id,
                    updated_at=datetime.now(UTC),
                )
                session.add(scene)
            else:
                redraw(scene, [*scene.elements, *added], access.user_id)
            return DrawOutput(board_id=board.id, version=scene.version, elements=len(added))

        return await self._effects.run(
            effect, context, EffectCall(key, DRAW.name, DrawOutput), append
        )
