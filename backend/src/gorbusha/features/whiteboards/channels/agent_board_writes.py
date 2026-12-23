"""Leo's `whiteboards.rename` and `whiteboards.delete`: the board itself (G8.13)."""

from uuid import UUID

from sqlalchemy import delete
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
    DELETE_BOARD,
    RENAME_BOARD,
    BoardChanged,
    BoardDeleted,
    DeleteBoard,
    RenameBoard,
)
from gorbusha.features.whiteboards.channels.agent_effects import (
    BoardEffects,
    EffectCall,
    board_of,
    planned,
)
from gorbusha.features.whiteboards.infrastructure.records import Whiteboard


class BoardWrites:
    """Plans, previews and executes renaming and deleting a board."""

    def __init__(self, effects: BoardEffects) -> None:
        self._effects = effects

    def bound(self) -> tuple[AgentTool, ...]:
        """The tools bound to their handlers."""
        return (
            WriteTool(RENAME_BOARD, self.plan_rename, self.preview, self.rename),
            WriteTool(DELETE_BOARD, self.plan_delete, self.preview, self.delete),
        )

    async def plan_rename(
        self, arguments: RenameBoard, context: ToolContext
    ) -> PlannedEffect | ToolError:
        """Check the title and find the board."""
        title = " ".join(arguments.title.split())
        if not title:
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "title"})
        return await self._plan(arguments.board_id, context, title)

    async def plan_delete(
        self, arguments: DeleteBoard, context: ToolContext
    ) -> PlannedEffect | ToolError:
        """Find the board."""
        return await self._plan(arguments.board_id, context, None)

    async def _plan(
        self, board_id: UUID, context: ToolContext, title: str | None
    ) -> PlannedEffect | ToolError:
        access = await self._effects.access(context, board_id)
        if access is None:
            return ToolError(ToolErrorCode.FORBIDDEN)
        return planned(access, board_id, None if title is None else {"title": title})

    async def preview(self, effect: PlannedEffect, context: ToolContext) -> Preview:
        """The card: what happens to which board."""
        title = effect.data.get("title")
        return Preview(
            words.CHANGE.key,
            {
                "action": "rename" if "title" in effect.data else "delete",
                "name": await self._effects.title(context, board_of(effect)),
                "title": title if isinstance(title, str) else None,
            },
        )

    async def rename(
        self, effect: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[BoardChanged]:
        """Give the board its new title."""
        title = str(effect.data["title"])

        async def change(session: AsyncSession, access: Access, board: Whiteboard) -> BoardChanged:
            del session, access
            board.title = title
            return BoardChanged(board_id=board.id, title=title)

        call = EffectCall(key, RENAME_BOARD.name, BoardChanged)
        return await self._effects.run(effect, context, call, change)

    async def delete(
        self, effect: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[BoardDeleted]:
        """Delete the board with its scene."""

        async def change(session: AsyncSession, access: Access, board: Whiteboard) -> BoardDeleted:
            del access
            board_id = board.id
            session.expunge(board)
            await session.execute(delete(Whiteboard).where(Whiteboard.id == board_id))
            return BoardDeleted(board_id=board_id)

        call = EffectCall(key, DELETE_BOARD.name, BoardDeleted)
        return await self._effects.run(effect, context, call, change)
