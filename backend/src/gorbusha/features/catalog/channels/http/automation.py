"""Manual catalogue recalculation (`/v1/catalog/automation`, G1.7)."""

from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.automation import (
    Automation,
    AutomationFacts,
    AutomationPatch,
    RunFacts,
)
from gorbusha.features.catalog.channels.http.access import AccountAccess, require_prices


class CatalogAutomationOut(BaseModel):
    """The account's recalculation settings."""

    auto_update: bool
    schedule: str
    recalc: bool
    new_items: bool
    notify: bool
    threshold: int
    notify_new_vendors: bool


class CatalogAutomationIn(BaseModel):
    """The settings to change."""

    model_config = ConfigDict(extra="forbid")

    auto_update: bool | None = None
    schedule: str | None = Field(default=None, max_length=32)
    recalc: bool | None = None
    new_items: bool | None = None
    notify: bool | None = None
    threshold: Annotated[int | None, Field(ge=0, le=100)] = None
    notify_new_vendors: bool | None = None


class CatalogRunOut(BaseModel):
    """One manual run."""

    id: UUID
    at: datetime
    action: str
    ok: bool
    detail: str | None


class CatalogRunList(BaseModel):
    """The latest runs."""

    items: list[CatalogRunOut]


def catalog_automation_out(facts: AutomationFacts) -> CatalogAutomationOut:
    return CatalogAutomationOut(
        auto_update=facts.auto_update,
        schedule=facts.schedule,
        recalc=facts.recalc,
        new_items=facts.new_items,
        notify=facts.notify,
        threshold=facts.threshold,
        notify_new_vendors=facts.notify_new_vendors,
    )


def catalog_run_out(facts: RunFacts) -> CatalogRunOut:
    return CatalogRunOut(
        id=facts.id, at=facts.at, action=facts.action, ok=facts.ok, detail=facts.detail
    )


def build_automation_router(
    automation: Automation, transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    """The supplier's manual recalculation settings and history."""
    router = APIRouter(prefix="/v1/catalog", tags=["catalog"])
    dependency = require_prices(transactions, ports)

    @router.get("/automation")
    async def read_settings(
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> CatalogAutomationOut:
        """The settings, or the defaults before the first save."""
        return catalog_automation_out(await automation.settings(access.home, access.account_id))

    @router.patch("/automation")
    async def change_settings(
        body: CatalogAutomationIn, access: Annotated[AccountAccess, Depends(dependency)]
    ) -> CatalogAutomationOut:
        """Change the settings; auto-update without a source is refused."""
        return catalog_automation_out(
            await automation.update(
                access.home,
                access.account_id,
                AutomationPatch(
                    auto_update=body.auto_update,
                    schedule=body.schedule,
                    recalc=body.recalc,
                    new_items=body.new_items,
                    notify=body.notify,
                    threshold=body.threshold,
                    notify_new_vendors=body.notify_new_vendors,
                ),
            )
        )

    @router.post("/automation/run")
    async def run_now(
        access: Annotated[AccountAccess, Depends(dependency)],
    ) -> CatalogRunOut:
        """Queue a full recalculation and record the run."""
        return catalog_run_out(await automation.run(access.home, access.account_id, access.user_id))

    @router.get("/automation/runs")
    async def list_runs(
        access: Annotated[AccountAccess, Depends(dependency)],
        limit: Annotated[int, Query(ge=1, le=50)] = 20,
    ) -> CatalogRunList:
        """The latest runs, newest first."""
        found = await automation.runs(access.home, access.account_id)
        return CatalogRunList(items=[catalog_run_out(item) for item in found[:limit]])

    return router
