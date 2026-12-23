"""Leo's `whiteboards.edit_element` and `whiteboards.delete_element`: one element (G8.13)."""

import json
from collections.abc import Mapping
from typing import Any
from uuid import UUID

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
from gorbusha.core.kernel.errors import AppError
from gorbusha.features.whiteboards.application.boards import Access
from gorbusha.features.whiteboards.channels import agent_previews as words
from gorbusha.features.whiteboards.channels.agent_board_specs import (
    DELETE_ELEMENT,
    EDIT_ELEMENT,
    DeleteElement,
    EditElement,
    ElementWriteOut,
)
from gorbusha.features.whiteboards.channels.agent_effects import (
    BoardEffects,
    EffectCall,
    locked_scene,
    not_found,
    planned,
    redraw,
)
from gorbusha.features.whiteboards.infrastructure.records import Whiteboard

ELEMENT_GONE = "whiteboard_element_not_found"


def bound_to(item: Mapping[str, object], element_id: str) -> bool:
    """Whether an element belongs to the deleted one: an arrow bound to it or its text."""
    if item.get("containerId") == element_id:
        return True
    for side in ("startBinding", "endBinding"):
        binding = item.get(side)
        if isinstance(binding, dict) and binding.get("elementId") == element_id:
            return True
    return False


def has_text(item: Mapping[str, object]) -> bool:
    """Whether the element's words can be changed: it is text or carries text."""
    return item.get("type") == "text" or isinstance(item.get("text"), str)


class ElementWrites:
    """Plans, previews and executes a change of one element."""

    def __init__(self, effects: BoardEffects) -> None:
        self._effects = effects

    def bound(self) -> tuple[AgentTool, ...]:
        """The tools bound to their handlers."""
        return (
            WriteTool(EDIT_ELEMENT, self.plan_edit, self.preview, self.edit),
            WriteTool(DELETE_ELEMENT, self.plan_delete, self.preview, self.delete),
        )

    async def plan_edit(
        self, arguments: EditElement, context: ToolContext
    ) -> PlannedEffect | ToolError:
        """Find the element and check that it carries text."""
        return await self._plan(arguments, context, arguments.text)

    async def plan_delete(
        self, arguments: DeleteElement, context: ToolContext
    ) -> PlannedEffect | ToolError:
        """Find the element."""
        return await self._plan(arguments, context, None)

    async def _plan(
        self, arguments: EditElement | DeleteElement, context: ToolContext, text: str | None
    ) -> PlannedEffect | ToolError:
        board_id, element_id = arguments.board_id, arguments.element_id
        access = await self._effects.access(context, board_id)
        if access is None:
            return ToolError(ToolErrorCode.FORBIDDEN)
        try:
            board = await self._effects.boards.read(access, board_id)
            scene = await self._effects.boards.scene(access, board_id)
        except AppError:
            return ToolError(ToolErrorCode.NOT_FOUND)
        found = _element(json.loads(scene.elements), element_id)
        if found is None:
            return ToolError(ToolErrorCode.NOT_FOUND)
        if text is not None and not has_text(found):
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "element_id"})
        action = "delete" if text is None else "edit"
        data = {"title": board.title, "element_id": element_id, "text": text, "action": action}
        return planned(access, board_id, data)

    async def preview(self, effect: PlannedEffect, context: ToolContext) -> Preview:
        """The card: what happens to an element of which board."""
        del context
        text = effect.data.get("text")
        return Preview(
            words.ELEMENT.key,
            {
                "action": str(effect.data.get("action")),
                "name": str(effect.data.get("title")),
                "text": text if isinstance(text, str) else None,
            },
        )

    async def edit(
        self, effect: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[ElementWriteOut]:
        """Put the new text into the element."""
        element_id, text = str(effect.data["element_id"]), str(effect.data.get("text") or "")

        async def change(
            session: AsyncSession, access: Access, board: Whiteboard
        ) -> ElementWriteOut:
            scene = await locked_scene(session, board.id)
            if scene is None or _element(scene.elements, element_id) is None:
                raise not_found(ELEMENT_GONE)
            worded = {"text": text, "originalText": text}
            elements = [
                {**item, **worded} if item.get("id") == element_id else item
                for item in scene.elements
            ]
            redraw(scene, elements, access.user_id)
            return _result(board.id, element_id, deleted=False)

        call = EffectCall(key, EDIT_ELEMENT.name, ElementWriteOut)
        return await self._effects.run(effect, context, call, change)

    async def delete(
        self, effect: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[ElementWriteOut]:
        """Take the element off the board with its text and the arrows bound to it."""
        element_id = str(effect.data["element_id"])

        async def change(
            session: AsyncSession, access: Access, board: Whiteboard
        ) -> ElementWriteOut:
            scene = await locked_scene(session, board.id)
            if scene is None or _element(scene.elements, element_id) is None:
                raise not_found(ELEMENT_GONE)
            kept = [
                item
                for item in scene.elements
                if item.get("id") != element_id and not bound_to(item, element_id)
            ]
            redraw(scene, kept, access.user_id)
            return _result(board.id, element_id, deleted=True)

        call = EffectCall(key, DELETE_ELEMENT.name, ElementWriteOut)
        return await self._effects.run(effect, context, call, change)


def _element(elements: list[dict[str, Any]], element_id: str) -> dict[str, Any] | None:
    return next((item for item in elements if item.get("id") == element_id), None)


def _result(board_id: UUID, element_id: str, *, deleted: bool) -> ElementWriteOut:
    return ElementWriteOut(board_id=board_id, element_id=element_id, deleted=deleted)
