"""The decisions model on the admin panel (`/v1/admin/decisions/model*`, ADR 0069).

Behind the admin's session (ADR 0049). Errors are the platform's envelope (ADR 0008):
`decisions_model_not_pinned`, `decisions_model_not_listed`, `decisions_model_not_zdr` (422)
and `openrouter_unreachable` (503).
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.decisions.application.model_admin import (
    DecisionModelAdmin,
    DecisionModelState,
)
from gorbusha.features.identity.contracts import require_admin


class AdminDecisionModel(BaseModel):
    """The model every decision asks and whether it may read people's text now."""

    model: str
    zero_retention: bool


class AdminDecisionModelChoice(BaseModel):
    """The pinned OpenRouter model to put in force."""

    model_config = ConfigDict(extra="forbid")

    model: Annotated[str, Field(min_length=3, max_length=120)]


class AdminDecisionModelOption(BaseModel):
    """One model of OpenRouter's decisions list."""

    openrouter_id: str
    name: str
    context_length: int


def state_of(state: DecisionModelState) -> AdminDecisionModel:
    """The contract's view of the model in force."""
    return AdminDecisionModel(model=state.model, zero_retention=state.zero_retention)


def build_admin_decision_model_router(admin: DecisionModelAdmin, ports: PortDirectory) -> APIRouter:
    """Read the decisions model, list the choices, choose one."""
    router = APIRouter(
        prefix="/v1/admin/decisions", tags=["admin"], dependencies=[Depends(require_admin(ports))]
    )

    @router.get("/model")
    async def decision_model() -> AdminDecisionModel:
        """The model in force and its zero-retention status."""
        return state_of(await admin.state())

    @router.get("/models")
    async def decision_models() -> list[AdminDecisionModelOption]:
        """OpenRouter's pinned decisions models, by name."""
        return [
            AdminDecisionModelOption(
                openrouter_id=model.id, name=model.name, context_length=model.context_length
            )
            for model in await admin.models()
        ]

    @router.put("/model")
    async def choose_decision_model(body: AdminDecisionModelChoice) -> AdminDecisionModel:
        """Put a pinned decisions model in force; it must keep nothing."""
        return state_of(await admin.choose(body.model))

    return router
