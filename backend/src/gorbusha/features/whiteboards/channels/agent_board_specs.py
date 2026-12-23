"""Leo's writes on whiteboards as the model sees them: arguments, results and tool specs (G8.13)."""

from datetime import timedelta
from typing import Final
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.features.whiteboards.channels import agent_previews as words

TOOLSET: Final = "whiteboards"

MAX_NODES: Final = 30

MAX_EDGES: Final = 60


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
    description="Rename one of the user's whiteboards.",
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
        "Change the text of one element on a whiteboard. Read the board first for its element ids."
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
