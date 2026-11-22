"""Saved catalogue views (`/v1/catalog/views`, G1.6b)."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.views import (
    SavedViewDraft,
    SavedViewFacts,
    SavedViews,
)
from gorbusha.features.catalog.channels.http.access import AccountAccess, require_prices


class SavedViewOut(BaseModel):
    """A saved filter and order."""

    id: UUID
    name: str
    filters: dict[str, Any]
    sort: dict[str, Any]
    system: bool


class SavedViewIn(BaseModel):
    """A new saved view."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, Field(min_length=1, max_length=120)]
    filters: dict[str, Any] = Field(default_factory=dict)
    sort: dict[str, Any] = Field(default_factory=dict)


class SavedViewList(BaseModel):
    """The member's saved views."""

    items: list[SavedViewOut]


def view_out(facts: SavedViewFacts) -> SavedViewOut:
    return SavedViewOut(
        id=facts.id,
        name=facts.name,
        filters=facts.filters,
        sort=facts.sort,
        system=facts.system,
    )


def build_views_router(
    views: SavedViews, transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    """The supplier's saved catalogue views."""
    router = APIRouter(prefix="/v1/catalog", tags=["catalog"])
    dependency = require_prices(transactions, ports)

    @router.get("/views")
    async def list_views(
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> SavedViewList:
        """The member's views in this account."""
        found = await views.list(access.home, access.account_id, access.user_id)
        return SavedViewList(items=[view_out(item) for item in found])

    @router.post("/views", status_code=201)
    async def create_view(
        body: SavedViewIn, access: Annotated[AccountAccess, Depends(dependency)]
    ) -> SavedViewOut:
        """Create a view; the name is unique for this member."""
        facts = await views.create(
            access.home,
            access.account_id,
            access.user_id,
            SavedViewDraft(body.name, body.filters, body.sort),
        )
        return view_out(facts)

    @router.delete("/views/{view_id}", status_code=204)
    async def delete_view(
        view_id: UUID, access: Annotated[AccountAccess, Depends(dependency)]
    ) -> Response:
        """Delete the member's view."""
        await views.delete(access.home, access.account_id, access.user_id, view_id)
        return Response(status_code=204)

    return router
