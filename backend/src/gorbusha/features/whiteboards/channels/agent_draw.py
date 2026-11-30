"""Leo's `whiteboards.draw`: blocks and arrows on a board, after the person approves (G8.13).

The model names boxes and links; the server lays them out when coordinates are missing,
turns them into Excalidraw elements and appends them to the board's scene. The write goes
through the Action Gateway: the card names the board and counts what will be added.
"""

import json
import secrets
from collections.abc import Awaitable, Callable, Mapping
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Any, Final, cast
from uuid import UUID

from pydantic import BaseModel, Field, JsonValue
from sqlalchemy import and_, delete, or_, select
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
from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.whiteboards.application.boards import Access, Whiteboards
from gorbusha.features.whiteboards.channels import agent_previews as words
from gorbusha.features.whiteboards.channels.agent_access import board_access
from gorbusha.features.whiteboards.infrastructure.records import Scene, Whiteboard

TOOLSET: Final = "whiteboards"
MAX_NODES: Final = 30
MAX_EDGES: Final = 60
FONT: Final = 16
CHAR: Final = 8.5
ORIGIN_X: Final = 80.0
ORIGIN_Y: Final = 180.0
BLUE: Final = "#0369a1"
SKY: Final = "#e0f2fe"


class Strict(BaseModel):
    model_config = {"extra": "forbid"}


class DrawNode(Strict):
    id: str = Field(min_length=1, max_length=40, description="A short id used by the links.")
    label: str = Field(min_length=1, max_length=120, description="The text inside the box.")
    x: float | None = Field(default=None, description="Left position; auto-laid out when omitted.")
    y: float | None = Field(default=None, description="Top position; auto-laid out when omitted.")
    width: float = Field(default=180, ge=80, le=600, description="The box's width.")
    height: float = Field(default=80, ge=40, le=400, description="The box's height.")


class DrawEdge(Strict):
    source: str = Field(description="The id of the box the arrow starts at.")
    target: str = Field(description="The id of the box the arrow points to.")
    label: str | None = Field(default=None, max_length=80, description="An optional arrow label.")


class DrawArgs(Strict):
    board_id: UUID = Field(description="The board id from whiteboards.list.")
    nodes: list[DrawNode] = Field(min_length=1, max_length=MAX_NODES, description="The boxes.")
    edges: list[DrawEdge] = Field(
        default_factory=list, max_length=MAX_EDGES, description="The arrows."
    )


class DrawOutput(BaseModel):
    board_id: UUID = Field(description="The board that changed.")
    version: int = Field(description="The scene version after the change.")
    elements: int = Field(description="How many elements were added.")


class RenameBoard(Strict):
    """Arguments of renaming a board."""

    board_id: UUID = Field(description="The board id from whiteboards.list.")
    title: str = Field(min_length=1, max_length=120, description="Its new title.")


class DeleteBoard(Strict):
    """Arguments of deleting a board."""

    board_id: UUID = Field(description="The board id from whiteboards.list.")


class BoardChanged(BaseModel):
    board_id: UUID = Field(description="The board that changed.")
    title: str = Field(description="Its title now.")


class BoardDeleted(BaseModel):
    board_id: UUID = Field(description="The board that is gone.")


class EditElement(Strict):
    board_id: UUID = Field(description="The board id from whiteboards.list.")
    element_id: str = Field(min_length=1, max_length=120, description="The element's id.")
    text: str = Field(min_length=1, max_length=500, description="Its new text.")


class DeleteElement(Strict):
    board_id: UUID = Field(description="The board id from whiteboards.list.")
    element_id: str = Field(min_length=1, max_length=120, description="The element's id.")


class ElementWriteOut(BaseModel):
    board_id: UUID = Field(description="The board that changed.")
    element_id: str = Field(description="The element.")
    deleted: bool = Field(description="Whether it is gone.")


DRAW: Final = ToolSpec(
    name="whiteboards.draw",
    toolset=TOOLSET,
    description=(
        "Draw a diagram on one of the user's boards: boxes with labels and arrows between "
        "them, laid out in a grid when x and y are omitted. The user approves the card first."
    ),
    input=DrawArgs,
    output=DrawOutput,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.COMPENSABLE,
    result_budget=600,
    timeout=timedelta(seconds=10),
    invalidates=("whiteboards",),
    previews=(words.DRAW,),
)
RENAME_BOARD: Final = ToolSpec(
    name="whiteboards.rename",
    toolset=TOOLSET,
    description=("Rename one of the user's whiteboards. The user approves the new title first."),
    input=RenameBoard,
    output=BoardChanged,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.REVERSIBLE,
    result_budget=400,
    timeout=timedelta(seconds=10),
    invalidates=("whiteboards",),
    previews=(words.CHANGE,),
)
DELETE_BOARD: Final = ToolSpec(
    name="whiteboards.delete",
    toolset=TOOLSET,
    description=(
        "Delete one of the user's whiteboards. The user approves a card with its title first."
    ),
    input=DeleteBoard,
    output=BoardDeleted,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.IRREVERSIBLE,
    result_budget=400,
    timeout=timedelta(seconds=10),
    invalidates=("whiteboards",),
    previews=(words.CHANGE,),
)
EDIT_ELEMENT: Final = ToolSpec(
    name="whiteboards.edit_element",
    toolset=TOOLSET,
    description=(
        "Change the text of one element on a whiteboard. Read the board first for its element "
        "ids. The user approves the card with the new text."
    ),
    input=EditElement,
    output=ElementWriteOut,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.REVERSIBLE,
    result_budget=400,
    timeout=timedelta(seconds=10),
    invalidates=("whiteboards",),
    previews=(words.ELEMENT,),
)
DELETE_ELEMENT: Final = ToolSpec(
    name="whiteboards.delete_element",
    toolset=TOOLSET,
    description=(
        "Delete one element from a whiteboard, with arrows bound to it. Read the board first "
        "for its element ids. The user approves the card first."
    ),
    input=DeleteElement,
    output=ElementWriteOut,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.IRREVERSIBLE,
    result_budget=400,
    timeout=timedelta(seconds=10),
    invalidates=("whiteboards",),
    previews=(words.ELEMENT,),
)
WHITEBOARDS_WRITES: Final = (
    DRAW,
    RENAME_BOARD,
    DELETE_BOARD,
    EDIT_ELEMENT,
    DELETE_ELEMENT,
)


def _bound_to(item: dict[str, Any], element_id: str) -> bool:
    """Whether an element belongs to the deleted one: an arrow bound to it or its text."""
    if item.get("containerId") == element_id:
        return True
    for side in ("startBinding", "endBinding"):
        binding = item.get(side)
        if isinstance(binding, dict) and binding.get("elementId") == element_id:
            return True
    return False


def _has_text(item: dict[str, Any]) -> bool:
    """Whether the element's words can be changed: it is text or carries text."""
    return item.get("type") == "text" or isinstance(item.get("text"), str)


def _access(context: ToolContext) -> Access | None:
    user, org = context.scope.user_id, context.scope.org_id
    if user is None or org is None:
        return None
    return Access(context.scope.home, user, org)


def _seed() -> int:
    return secrets.randbelow(2_000_000_000)


def _now_ms() -> int:
    return int(datetime.now(UTC).timestamp() * 1000)


def _base(  # noqa: PLR0913, PLR0917
    kind: str, element_id: str, x: float, y: float, width: float, height: float, index: int
) -> dict[str, Any]:
    return {
        "id": element_id, "type": kind, "x": x, "y": y, "width": width, "height": height,
        "angle": 0, "strokeColor": BLUE, "backgroundColor": "transparent",
        "fillStyle": "solid", "strokeWidth": 2, "strokeStyle": "solid", "roughness": 1,
        "opacity": 100, "groupIds": [], "frameId": None, "roundness": None,
        "seed": _seed(), "version": 1, "versionNonce": _seed(), "isDeleted": False,
        "boundElements": None, "updated": _now_ms(), "link": None, "locked": False,
        "index": f"a{index}",
    }  # fmt: skip


def _text(  # noqa: PLR0913, PLR0917
    parent: str, label: str, x: float, y: float, width: float, height: float, index: int
) -> dict[str, Any]:
    text = _base("text", f"{parent}-text", x, y, width, height, index)
    text.update({
        "strokeColor": BLUE, "text": label, "fontSize": FONT, "fontFamily": 5,
        "textAlign": "center", "verticalAlign": "middle", "containerId": parent,
        "originalText": label, "autoResize": True, "lineHeight": 1.25,
    })  # fmt: skip
    return text


def _node_rect(
    node: DrawNode, index: int, x: float, y: float
) -> tuple[dict[str, Any], dict[str, Any]]:
    rect = _base("rectangle", f"leo-{node.id}", x, y, node.width, node.height, index)
    rect.update({"backgroundColor": SKY, "roundness": {"type": 3}, "boundElements": []})
    text_w = max(40.0, min(node.width - 12, len(node.label) * CHAR))
    text_h = FONT * 1.25
    text = _text(
        f"leo-{node.id}", node.label,
        x + (node.width - text_w) / 2, y + (node.height - text_h) / 2,
        text_w, text_h, index + 1,
    )  # fmt: skip
    return rect, text


def _arrow(
    source: dict[str, Any], target: dict[str, Any], label: str | None, index: int
) -> dict[str, Any]:
    sx, sy = source["x"], source["y"]
    sw, sh = source["width"], source["height"]
    tx, ty, th = target["x"], target["y"], target["height"]
    start_x, start_y = sx + sw, sy + sh / 2
    end_x, end_y = tx, ty + th / 2
    dx, dy = end_x - start_x, end_y - start_y
    arrow = _base("arrow", f"leo-edge-{index}", start_x, start_y, abs(dx), abs(dy), index)
    arrow.update({
        "points": [[0, 0], [dx, dy]], "lastCommittedPoint": None,
        "startBinding": {"elementId": source["id"], "focus": 0, "gap": 1},
        "endBinding": {"elementId": target["id"], "focus": 0, "gap": 1},
        "startArrowhead": None, "endArrowhead": "arrow", "elbowed": False,
    })  # fmt: skip
    if label:
        arrow["label"] = {"text": label, "fontSize": FONT}
    return arrow


def diagram_elements(nodes: list[DrawNode], edges: list[DrawEdge]) -> list[dict[str, Any]]:
    """Excalidraw elements for the diagram, appended after the board's own."""
    boxes: dict[str, dict[str, Any]] = {}
    elements: list[dict[str, Any]] = []
    index = 1000
    for position, node in enumerate(nodes):
        x = node.x if node.x is not None else ORIGIN_X + (position % 3) * 300
        y = node.y if node.y is not None else ORIGIN_Y + (position // 3) * 180
        rect, text = _node_rect(node, index, x, y)
        boxes[node.id] = rect
        elements.extend((rect, text))
        index += 2
    for position, edge in enumerate(edges):
        source, target = boxes.get(edge.source), boxes.get(edge.target)
        if source is None or target is None:
            continue
        arrow = _arrow(source, target, edge.label, index + position)
        elements.append(arrow)
        for box in (source, target):
            bound = box.get("boundElements")
            if isinstance(bound, list):
                bound.append({"type": "arrow", "id": arrow["id"]})
    return elements


class WhiteboardWrites:
    """Plans, previews and executes adding a diagram to a board."""

    def __init__(
        self,
        transactions: HomeTransactions,
        boards: Whiteboards,
        items: ActionItems,
        ports: PortDirectory,
    ) -> None:
        self._transactions = transactions
        self._boards = boards
        self._items = items
        self._ports = ports

    def bound(self) -> tuple[AgentTool, ...]:
        return (
            WriteTool(DRAW, self.plan, self.preview, self.execute),
            WriteTool(RENAME_BOARD, self.plan_rename, self.preview_change, self.execute_rename),
            WriteTool(DELETE_BOARD, self.plan_delete, self.preview_change, self.execute_delete),
            WriteTool(
                EDIT_ELEMENT,
                self.plan_edit_element,
                self.preview_element,
                self.execute_edit_element,
            ),
            WriteTool(
                DELETE_ELEMENT,
                self.plan_delete_element,
                self.preview_element,
                self.execute_delete_element,
            ),
        )

    async def plan(self, arguments: DrawArgs, context: ToolContext) -> PlannedEffect | ToolError:
        access = await board_access(
            self._transactions, self._ports, self._boards, context, arguments.board_id
        )
        if access is None:
            return ToolError(ToolErrorCode.FORBIDDEN)
        ids = [node.id for node in arguments.nodes]
        if len(set(ids)) != len(ids):
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "nodes"})
        known = set(ids)
        if any(edge.source not in known or edge.target not in known for edge in arguments.edges):
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "edges"})
        data = {
            "nodes": [node.model_dump() for node in arguments.nodes],
            "edges": [edge.model_dump() for edge in arguments.edges],
            "account_id": None if access.account_id is None else str(access.account_id),
        }
        return PlannedEffect(
            (str(arguments.board_id),),
            cast(Mapping[str, JsonValue], data),
            org_id=access.account_id,
        )

    async def preview(self, planned: PlannedEffect, context: ToolContext) -> Preview:
        board_id = UUID(planned.targets[0])
        name = "…"
        access = await board_access(
            self._transactions, self._ports, self._boards, context, board_id
        )
        if access is not None:
            try:
                name = (await self._boards.read(access, board_id)).title
            except AppError:
                name = "…"
        nodes = planned.data.get("nodes")
        edges = planned.data.get("edges")
        return Preview(
            words.DRAW.key,
            {
                "name": name,
                "nodes": len(nodes) if isinstance(nodes, list) else 0,
                "edges": len(edges) if isinstance(edges, list) else 0,
            },
        )

    async def execute(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[DrawOutput]:
        user = context.scope.user_id
        if user is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        account = planned.data.get("account_id")
        access = Access(
            context.scope.home,
            user,
            UUID(str(account)) if account is not None else None,
        )
        board_id = UUID(planned.targets[0])
        raw_nodes = planned.data.get("nodes")
        raw_edges = planned.data.get("edges")
        nodes = (
            [DrawNode.model_validate(item) for item in raw_nodes]
            if isinstance(raw_nodes, list)
            else []
        )
        edges = (
            [DrawEdge.model_validate(item) for item in raw_edges]
            if isinstance(raw_edges, list)
            else []
        )
        added = diagram_elements(nodes, edges)

        async def effect(session: AsyncSession) -> DrawOutput:
            found = await self._board(session, access, board_id)
            if found is None:
                raise AppError("whiteboard_not_found", HTTPStatus.NOT_FOUND)
            row = await session.scalar(
                select(Scene).where(Scene.whiteboard_id == board_id).with_for_update()
            )
            if row is None:
                row = Scene(
                    whiteboard_id=board_id,
                    user_id=access.user_id,
                    org_id=access.account_id,
                    version=1,
                    elements=added,
                    files={},
                    updated_by=access.user_id,
                    updated_at=datetime.now(UTC),
                )
                session.add(row)
            else:
                row.version += 1
                row.elements = [*row.elements, *added]
                row.updated_by = access.user_id
                row.updated_at = datetime.now(UTC)
            found.updated_at = datetime.now(UTC)
            await session.flush()
            return DrawOutput(board_id=board_id, version=row.version, elements=len(added))

        try:
            scope = TenancyScope(context.scope.home, user, access.account_id)
            async with self._transactions.begin(scope) as session:
                outcome = await self._items.once(
                    session, (key, DRAW.name, 1), DrawOutput, lambda: effect(session)
                )
                return ToolResult(outcome)
        except AppError as error:
            return ToolResult.failed(
                ToolErrorCode.NOT_FOUND
                if error.status == HTTPStatus.NOT_FOUND
                else ToolErrorCode.FAILED
            )

    async def plan_rename(
        self, arguments: RenameBoard, context: ToolContext
    ) -> PlannedEffect | ToolError:
        title = " ".join(arguments.title.split())
        if not title:
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "title"})
        access = await board_access(
            self._transactions, self._ports, self._boards, context, arguments.board_id
        )
        if access is None:
            return ToolError(ToolErrorCode.FORBIDDEN)
        try:
            await self._boards.read(access, arguments.board_id)
        except AppError:
            return ToolError(ToolErrorCode.NOT_FOUND)
        data = {
            "account_id": None if access.account_id is None else str(access.account_id),
            "title": title,
        }
        return PlannedEffect((str(arguments.board_id),), data, org_id=access.account_id)

    async def plan_delete(
        self, arguments: DeleteBoard, context: ToolContext
    ) -> PlannedEffect | ToolError:
        access = await board_access(
            self._transactions, self._ports, self._boards, context, arguments.board_id
        )
        if access is None:
            return ToolError(ToolErrorCode.FORBIDDEN)
        try:
            await self._boards.read(access, arguments.board_id)
        except AppError:
            return ToolError(ToolErrorCode.NOT_FOUND)
        data = {"account_id": None if access.account_id is None else str(access.account_id)}
        return PlannedEffect((str(arguments.board_id),), data, org_id=access.account_id)

    async def preview_change(self, planned: PlannedEffect, context: ToolContext) -> Preview:
        board_id = UUID(planned.targets[0])
        access = await board_access(
            self._transactions, self._ports, self._boards, context, board_id
        )
        name = "…"
        if access is not None:
            with suppress(AppError):
                name = (await self._boards.read(access, board_id)).title
        action = "rename" if "title" in planned.data else "delete"
        raw_title = planned.data.get("title")
        return Preview(
            words.CHANGE.key,
            {
                "action": action,
                "name": name,
                "title": raw_title if isinstance(raw_title, str) else None,
            },
        )

    async def execute_rename(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[BoardChanged]:
        user = context.scope.user_id
        if user is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        account = planned.data.get("account_id")
        account_id = None if account is None else UUID(str(account))
        board_id = UUID(planned.targets[0])
        title = str(planned.data["title"])

        async def effect(session: AsyncSession) -> BoardChanged:
            row = await self._board(session, Access(context.scope.home, user, account_id), board_id)
            if row is None:
                raise AppError("whiteboard_not_found", HTTPStatus.NOT_FOUND)
            row.title = title
            row.updated_at = datetime.now(UTC)
            return BoardChanged(board_id=board_id, title=title)

        return await self._once(context, key, RENAME_BOARD.name, BoardChanged, effect)

    async def execute_delete(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[BoardDeleted]:
        user = context.scope.user_id
        if user is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        account = planned.data.get("account_id")
        account_id = None if account is None else UUID(str(account))
        board_id = UUID(planned.targets[0])

        async def effect(session: AsyncSession) -> BoardDeleted:
            row = await self._board(session, Access(context.scope.home, user, account_id), board_id)
            if row is None:
                raise AppError("whiteboard_not_found", HTTPStatus.NOT_FOUND)
            await session.execute(delete(Whiteboard).where(Whiteboard.id == board_id))
            return BoardDeleted(board_id=board_id)

        return await self._once(context, key, DELETE_BOARD.name, BoardDeleted, effect)

    async def plan_edit_element(
        self, arguments: EditElement, context: ToolContext
    ) -> PlannedEffect | ToolError:
        return await self._element_plan(
            arguments.board_id, arguments.element_id, context, "edit", arguments.text
        )

    async def plan_delete_element(
        self, arguments: DeleteElement, context: ToolContext
    ) -> PlannedEffect | ToolError:
        return await self._element_plan(
            arguments.board_id, arguments.element_id, context, "delete", None
        )

    async def _element_plan(
        self,
        board_id: UUID,
        element_id: str,
        context: ToolContext,
        action: str,
        text: str | None,
    ) -> PlannedEffect | ToolError:
        access = await board_access(
            self._transactions, self._ports, self._boards, context, board_id
        )
        if access is None:
            return ToolError(ToolErrorCode.FORBIDDEN)
        try:
            board = await self._boards.read(access, board_id)
            scene = await self._boards.scene(access, board_id)
        except AppError:
            return ToolError(ToolErrorCode.NOT_FOUND)
        elements = json.loads(scene.elements)
        found = next(
            (
                item
                for item in elements
                if isinstance(item, dict) and item.get("id") == element_id
            ),
            None,
        )
        if found is None:
            return ToolError(ToolErrorCode.NOT_FOUND)
        if action == "edit" and not _has_text(found):
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "element_id"})
        data: dict[str, JsonValue] = {
            "account_id": None if access.account_id is None else str(access.account_id),
            "title": board.title,
            "element_id": element_id,
            "text": text,
            "action": action,
        }
        return PlannedEffect((str(board_id),), data, org_id=access.account_id)

    async def preview_element(self, planned: PlannedEffect, context: ToolContext) -> Preview:
        del context
        data = dict(planned.data)
        raw_text = data.get("text")
        return Preview(
            words.ELEMENT.key,
            {
                "action": str(data.get("action")),
                "name": str(data.get("title")),
                "text": raw_text if isinstance(raw_text, str) else None,
            },
        )

    async def execute_edit_element(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[ElementWriteOut]:
        return await self._element_effect(planned, context, key, EDIT_ELEMENT.name, edit=True)

    async def execute_delete_element(
        self, planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[ElementWriteOut]:
        return await self._element_effect(planned, context, key, DELETE_ELEMENT.name, edit=False)

    async def _element_effect(
        self, planned: PlannedEffect, context: ToolContext, key: str, tool: str, *, edit: bool
    ) -> ToolResult[ElementWriteOut]:
        user = context.scope.user_id
        if user is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        account = planned.data.get("account_id")
        account_id = None if account is None else UUID(str(account))
        board_id = UUID(planned.targets[0])
        element_id = str(planned.data["element_id"])
        text = str(planned.data.get("text") or "")

        async def effect(session: AsyncSession) -> ElementWriteOut:
            board = await self._board(
                session, Access(context.scope.home, user, account_id), board_id
            )
            if board is None:
                raise AppError("whiteboard_not_found", HTTPStatus.NOT_FOUND)
            row = await session.scalar(
                select(Scene).where(Scene.whiteboard_id == board_id).with_for_update()
            )
            if row is None:
                raise AppError("whiteboard_not_found", HTTPStatus.NOT_FOUND)
            elements = list(row.elements)
            found = next((item for item in elements if item.get("id") == element_id), None)
            if found is None:
                raise AppError("whiteboard_element_not_found", HTTPStatus.NOT_FOUND)
            if edit:
                found["text"] = text
                found["originalText"] = text
                result = ElementWriteOut(board_id=board_id, element_id=element_id, deleted=False)
            else:
                row.elements = [
                    item
                    for item in elements
                    if item.get("id") != element_id and not _bound_to(item, element_id)
                ]
                result = ElementWriteOut(board_id=board_id, element_id=element_id, deleted=True)
            row.version += 1
            row.updated_at = datetime.now(UTC)
            row.updated_by = user
            board.updated_at = datetime.now(UTC)
            await session.flush()
            return result

        return await self._element_once(context, key, tool, effect, account_id)

    async def _element_once(
        self,
        context: ToolContext,
        key: str,
        tool: str,
        effect: Callable[[AsyncSession], Awaitable[ElementWriteOut]],
        account_id: UUID | None,
    ) -> ToolResult[ElementWriteOut]:
        try:
            scope = TenancyScope(context.scope.home, context.scope.user_id, account_id)
            async with self._transactions.begin(scope) as session:
                outcome = await self._items.once(
                    session, (key, tool, 1), ElementWriteOut, lambda: effect(session)
                )
            return ToolResult(outcome)
        except AppError as error:
            return ToolResult.failed(
                ToolErrorCode.NOT_FOUND
                if error.status == HTTPStatus.NOT_FOUND
                else ToolErrorCode.FAILED
            )

    async def _once[O: BaseModel](
        self,
        context: ToolContext,
        key: str,
        tool: str,
        output: type[O],
        effect: Callable[[AsyncSession], Awaitable[O]],
    ) -> ToolResult[O]:
        try:
            scope = TenancyScope(context.scope.home, context.scope.user_id, context.scope.org_id)
            async with self._transactions.begin(scope) as session:
                outcome = await self._items.once(
                    session, (key, tool, 1), output, lambda: effect(session)
                )
            return ToolResult(outcome)
        except AppError as error:
            return ToolResult.failed(
                ToolErrorCode.NOT_FOUND
                if error.status == HTTPStatus.NOT_FOUND
                else ToolErrorCode.FAILED
            )

    async def _board(
        self, session: AsyncSession, access: Access, board_id: UUID
    ) -> Whiteboard | None:
        visible = or_(
            Whiteboard.org_id == access.account_id,
            and_(Whiteboard.org_id.is_(None), Whiteboard.user_id == access.user_id),
        )
        return await session.scalar(
            select(Whiteboard).where(Whiteboard.id == board_id, visible).with_for_update()
        )
