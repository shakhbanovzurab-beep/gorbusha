"""Run a safe open GET from the documentation (G5.7)."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.api_access.application.access import ApiAccess
from gorbusha.features.api_access.application.playground import Playground
from gorbusha.features.api_access.channels.http.access import require_team


class PlaygroundIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key_id: UUID
    path: Annotated[str, Field(min_length=1, max_length=2048)]


class PlaygroundOut(BaseModel):
    status: int
    duration_ms: int
    request_id: str
    body: Any


def build_playground_router(
    playground: Playground, transactions: Transactions, ports: PortDirectory
) -> APIRouter:
    router = APIRouter(prefix="/v1/api-access/{account}/playground", tags=["api-access"])
    dependency = require_team(transactions, ports)

    @router.post("")
    async def run(
        access: Annotated[ApiAccess, Depends(dependency)], body: PlaygroundIn
    ) -> PlaygroundOut:
        facts = await playground.run(access, body.key_id, body.path)
        return PlaygroundOut(
            status=facts.status,
            duration_ms=facts.duration_ms,
            request_id=facts.request_id,
            body=facts.body,
        )

    return router
