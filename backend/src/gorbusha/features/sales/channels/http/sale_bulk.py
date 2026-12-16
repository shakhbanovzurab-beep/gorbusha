"""Bulk status changes and deletion of a store's sales (G3.2)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.features.sales.application.manage import SalesManage
from gorbusha.features.sales.channels.http.access import SalesAccess, SalesDependency
from gorbusha.features.sales.domain.sales import SaleStatus


class SaleIdsIn(BaseModel):
    """The selected sales of a bulk action."""

    model_config = ConfigDict(extra="forbid")

    ids: list[UUID] = Field(min_length=1, max_length=500)


class SaleBulkStatusIn(BaseModel):
    """The selected sales and the status they all move to."""

    model_config = ConfigDict(extra="forbid")

    ids: list[UUID] = Field(min_length=1, max_length=500)
    status: SaleStatus
    reason: str = Field(default="", max_length=300)


class SaleBulkResultOut(BaseModel):
    """How many selected sales the bulk action changed."""

    updated: int = 0
    deleted: int = 0


def add_bulk_routes(router: APIRouter, manage: SalesManage, dependency: SalesDependency) -> None:
    """Register the bulk status and delete routes on the sales router."""

    @router.post("/bulk/status")
    async def bulk_status(
        body: SaleBulkStatusIn,
        access: Annotated[SalesAccess, Depends(dependency)],
    ) -> SaleBulkResultOut:
        """Set the same status on several selected sales at once."""
        updated = await manage.change_status_many(
            access.account_id, tuple(body.ids), body.status, body.reason
        )
        return SaleBulkResultOut(updated=updated)

    @router.post("/bulk/delete")
    async def bulk_delete(
        body: SaleIdsIn,
        access: Annotated[SalesAccess, Depends(dependency)],
    ) -> SaleBulkResultOut:
        """Delete several selected sales and their lines at once."""
        deleted = await manage.delete_many(access.account_id, tuple(body.ids))
        return SaleBulkResultOut(deleted=deleted)
