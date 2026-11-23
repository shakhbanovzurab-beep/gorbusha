"""The whiteboard routes: boards, their scene and duplication (G8.13)."""

import json
from datetime import datetime
from http import HTTPStatus
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.whiteboards.application.boards import (
    Access,
    BoardFacts,
    SceneDraft,
    SceneFacts,
    Whiteboards,
)
from gorbusha.features.whiteboards.channels.http.access import whiteboard_principal


class BoardOut(BaseModel):
    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class BoardBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=120)


class SceneBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    elements: list[dict[str, Any]]
    files: dict[str, Any] = Field(default_factory=dict)
    version: int = Field(ge=0)

    def draft(self) -> SceneDraft:
        return SceneDraft(self.elements, self.files, self.version)


class SceneOut(BaseModel):
    elements: list[dict[str, Any]]
    files: dict[str, Any]
    version: int
    updated_at: datetime | None


def board_out(facts: BoardFacts) -> BoardOut:
    return BoardOut(
        id=facts.id,
        title=facts.title,
        created_at=facts.created_at,
        updated_at=facts.updated_at,
    )


def scene_out(facts: SceneFacts) -> SceneOut:
    return SceneOut(
        elements=json.loads(facts.elements),
        files=json.loads(facts.files),
        version=facts.version,
        updated_at=facts.updated_at,
    )


def build_whiteboards_router(
    boards: Whiteboards, transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    """The person's and the account's boards."""
    router = APIRouter(prefix="/v1/whiteboards", tags=["whiteboards"])
    signed_in = Annotated[Principal, Depends(whiteboard_principal(transactions, ports))]

    def access_of(principal: Principal) -> Access:
        return Access(principal.home, principal.user_id, principal.account_id)

    @router.get("")
    async def list_boards(principal: signed_in) -> list[BoardOut]:
        return [board_out(item) for item in await boards.list(access_of(principal))]

    @router.post("", status_code=HTTPStatus.CREATED)
    async def create_board(principal: signed_in, body: BoardBody) -> BoardOut:
        return board_out(await boards.create(access_of(principal), body.title))

    @router.get("/{board_id}")
    async def read_board(principal: signed_in, board_id: UUID) -> BoardOut:
        return board_out(await boards.read(access_of(principal), board_id))

    @router.patch("/{board_id}")
    async def rename_board(principal: signed_in, board_id: UUID, body: BoardBody) -> BoardOut:
        return board_out(await boards.rename(access_of(principal), board_id, body.title))

    @router.delete("/{board_id}", status_code=HTTPStatus.NO_CONTENT)
    async def delete_board(principal: signed_in, board_id: UUID) -> None:
        await boards.delete(access_of(principal), board_id)

    @router.post("/{board_id}/duplicate", status_code=HTTPStatus.CREATED)
    async def duplicate_board(principal: signed_in, board_id: UUID) -> BoardOut:
        return board_out(await boards.duplicate(access_of(principal), board_id))

    @router.get("/{board_id}/scene")
    async def read_scene(principal: signed_in, board_id: UUID) -> SceneOut:
        return scene_out(await boards.scene(access_of(principal), board_id))

    @router.put("/{board_id}/scene")
    async def save_scene(principal: signed_in, board_id: UUID, body: SceneBody) -> SceneOut:
        version = await boards.save(access_of(principal), board_id, body.draft())
        facts = await boards.scene(access_of(principal), board_id)
        return SceneOut(
            elements=body.elements, files=body.files, version=version, updated_at=facts.updated_at
        )

    return router
