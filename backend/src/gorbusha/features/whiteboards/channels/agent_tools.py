"""Leo's `boards` toolset: the person's and the account's whiteboards (G8.13).

Two reads: the list of boards and one board's scene summarised as its text and the kinds of
elements it holds. A full Excalidraw scene is too large for a turn, so the tool distils it.
The access is the person's, with the panel's account, never an id the model names.
"""

import json
from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.whiteboards.application.boards import Whiteboards
from gorbusha.features.whiteboards.channels.agent_access import board_access, visible_boards

TOOLSET: Final = "whiteboards"
BUDGET: Final = 3_500
TEXT_CAP: Final = 200


class Strict(BaseModel):
    model_config = {"extra": "forbid"}


class ListBoards(Strict):
    pass


class BoardItem(BaseModel):
    id: str = Field(description="The board's id.")
    title: str = Field(description="The board's title.")
    updated_at: datetime = Field(description="When it last changed.")


class BoardsOutput(BaseModel):
    boards: list[BoardItem] = Field(description="Boards, most recently changed first.")


class ReadBoard(Strict):
    board_id: UUID = Field(description="The board id from whiteboards.list.")


class BoardElement(BaseModel):
    id: str = Field(description="The element's id, for whiteboards.edit_element/delete_element.")
    type: str = Field(description="Its Excalidraw kind.")
    text: str | None = Field(description="Its words, when it has any.")


class BoardRead(BaseModel):
    id: str = Field(description="The board's id.")
    title: str = Field(description="The board's title.")
    updated_at: datetime = Field(description="When it last changed.")
    elements: int = Field(description="How many elements the scene holds.")
    types: dict[str, int] = Field(description="How many elements of each kind.")
    text: list[str] = Field(description="The words on the board, in reading order.")
    element_ids: list[BoardElement] = Field(
        description="Up to 100 elements with their ids, kinds and words."
    )


LIST: Final = ToolSpec(
    name="whiteboards.list",
    toolset=TOOLSET,
    description=(
        "List the person's whiteboards, most recently changed first: their ids, titles and "
        "when they changed. Use it to find a board before reading it."
    ),
    input=ListBoards,
    output=BoardsOutput,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=5),
)
READ: Final = ToolSpec(
    name="whiteboards.read",
    toolset=TOOLSET,
    description=(
        "Read one whiteboard: its title, how many elements it holds, the kinds of elements "
        "and the words written on it. Use it for questions about what a board contains or "
        "what a team drew."
    ),
    input=ReadBoard,
    output=BoardRead,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=5),
)
BOARDS_TOOLS: Final = (LIST, READ)


def _text_of(element: dict[str, object]) -> str | None:
    for field in ("text", "originalText"):
        value = element.get(field)
        if isinstance(value, str) and value.strip():
            return value.strip()
    label = element.get("label")
    if isinstance(label, dict):
        value = label.get("text")
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def whiteboard_tools(
    boards: Whiteboards, transactions: HomeTransactions, ports: PortDirectory
) -> tuple[ReadTool[ListBoards, BoardsOutput], ReadTool[ReadBoard, BoardRead]]:
    async def list_boards(arguments: ListBoards, context: ToolContext) -> ToolResult[BoardsOutput]:
        del arguments
        found = await visible_boards(transactions, ports, boards, context)
        return ToolResult(
            BoardsOutput(
                boards=[
                    BoardItem(id=str(item.id), title=item.title, updated_at=item.updated_at)
                    for item in found
                ]
            )
        )

    async def read_board(arguments: ReadBoard, context: ToolContext) -> ToolResult[BoardRead]:
        access = await board_access(transactions, ports, boards, context, arguments.board_id)
        if access is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        try:
            board = await boards.read(access, arguments.board_id)
            scene = await boards.scene(access, arguments.board_id)
        except AppError:
            return ToolResult.failed(ToolErrorCode.NOT_FOUND)
        elements = json.loads(scene.elements)
        rows = [item for item in elements if isinstance(item, dict)]
        types: dict[str, int] = {}
        text: list[str] = []
        with_ids: list[BoardElement] = []
        for item in rows:
            kind = str(item.get("type") or "unknown")
            types[kind] = types.get(kind, 0) + 1
            words = _text_of(item)
            if words and len(text) < TEXT_CAP:
                text.append(words)
            if len(with_ids) < 100 and isinstance(item.get("id"), str):
                with_ids.append(BoardElement(id=str(item["id"]), type=kind, text=words))
        return ToolResult(
            BoardRead(
                id=str(board.id),
                title=board.title,
                updated_at=board.updated_at,
                elements=len(rows),
                types=types,
                text=text,
                element_ids=with_ids,
            )
        )

    return (ReadTool(LIST, list_boards), ReadTool(READ, read_board))
