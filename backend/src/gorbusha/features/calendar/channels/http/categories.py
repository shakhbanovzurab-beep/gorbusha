"""The account's calendar categories: list and change names and colours (G8.5 upgrade)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.calendar.application.categories import CalendarCategories, CategoryFacts
from gorbusha.features.calendar.channels.http.access import CalendarAccess, require_calendar


class CategoryIn(BaseModel):
    """A category's name and colour."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, Field(min_length=1, max_length=120)]
    color: Annotated[str, Field(min_length=7, max_length=7)]


class CategoryPatch(BaseModel):
    """What to rename or recolour; absent fields stay as they are."""

    model_config = ConfigDict(extra="forbid")

    name: Annotated[str | None, Field(min_length=1, max_length=120)] = None
    color: Annotated[str | None, Field(min_length=7, max_length=7)] = None


class CategoryOut(BaseModel):
    id: UUID
    name: str
    color: str
    position: int


def _out(facts: CategoryFacts) -> CategoryOut:
    return CategoryOut(id=facts.id, name=facts.name, color=facts.color, position=facts.position)


def build_categories_router(
    categories: CalendarCategories, transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    """List, create, change and delete the account's event categories."""
    router = APIRouter(prefix="/v1/calendar/categories", tags=["calendar"])
    access = require_calendar(transactions, ports)

    @router.get("")
    async def list_categories(
        who: Annotated[CalendarAccess, Depends(access)]
    ) -> list[CategoryOut]:
        """The account's categories, in their order."""
        return [ _out(item) for item in await categories.list(who.home, who.account_id) ]

    @router.post("", status_code=201)
    async def create_category(
        who: Annotated[CalendarAccess, Depends(access)], body: CategoryIn
    ) -> CategoryOut:
        """A new category; a repeated name is 409."""
        return _out(await categories.create(who.home, who.account_id, body.name, body.color))

    @router.patch("/{category_id}")
    async def change_category(
        who: Annotated[CalendarAccess, Depends(access)],
        category_id: UUID,
        body: CategoryPatch,
    ) -> CategoryOut:
        """Rename or recolour a category."""
        return _out(
            await categories.update(
                who.home, who.account_id, category_id, body.name, body.color
            )
        )

    @router.delete("/{category_id}", status_code=204)
    async def delete_category(
        who: Annotated[CalendarAccess, Depends(access)], category_id: UUID
    ) -> Response:
        """Delete a category; its events stay and keep their own colour."""
        await categories.delete(who.home, who.account_id, category_id)
        return Response(status_code=204)

    return router
