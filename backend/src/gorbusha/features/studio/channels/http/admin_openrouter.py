"""OpenRouter's text models for the admin's picker of Leo's models (ADR 0074, ADR 0095).

`GET /v1/admin/ai-models/openrouter?output=text|transcription` lists OpenRouter's models
with that output, by name, with whether they read pictures: text models for Leo, transcription
models for meetings; `openrouter_unreachable` (503) when the list cannot be read now. Picking
one adds it to the catalogue before it becomes a default.
"""

from typing import Literal

from fastapi import APIRouter, Depends

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import require_admin
from gorbusha.features.studio.application.ai_models_screen import AiModelsScreen
from gorbusha.features.studio.channels.http.admin_ai_models_views import (
    AdminOpenRouterModel,
    openrouter_model_of,
)
from gorbusha.features.studio.channels.http.refusals import refused


def build_admin_openrouter_router(screen: AiModelsScreen, ports: PortDirectory) -> APIRouter:
    """The picker's list behind the admin's session."""
    router = APIRouter(
        prefix="/v1/admin/ai-models", tags=["admin"], dependencies=[Depends(require_admin(ports))]
    )

    @router.get("/openrouter")
    async def openrouter_models(
        output: Literal["text", "transcription"] = "text",
    ) -> list[AdminOpenRouterModel]:
        """OpenRouter's text models for Leo, or its transcription models for meetings."""
        with refused():
            listed = await screen.openrouter_models(output)
        return [openrouter_model_of(model) for model in listed]

    return router
