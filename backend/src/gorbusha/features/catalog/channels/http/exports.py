"""Server-built catalogue exports (`/v1/catalog/exports`, G1.6c)."""

from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.exports import CatalogExports, ExportDraft, ExportFacts
from gorbusha.features.catalog.channels.http.access import AccountAccess, require_prices


class ExportIn(BaseModel):
    """What the export form sends."""

    model_config = ConfigDict(extra="forbid")

    scope: str = "all"
    format: str
    fields: list[str] = Field(min_length=1)
    keys: list[str] = Field(default_factory=list, max_length=5_000)
    offers: list[UUID] = Field(
        default_factory=list,
        max_length=5_000,
        description="The positions of these products to write; none means every one.",
    )
    filters: dict[str, Any] = Field(default_factory=dict)


class ExportOut(BaseModel):
    """The export job and, when ready, its signed link."""

    export_id: UUID
    state: str
    format: str
    download_url: str | None
    size_bytes: int | None
    expires_at: datetime | None
    error_code: str | None


def export_out(facts: ExportFacts) -> ExportOut:
    return ExportOut(
        export_id=facts.id,
        state=facts.state,
        format=facts.format,
        download_url=facts.download_url,
        size_bytes=facts.size_bytes,
        expires_at=facts.expires_at,
        error_code=facts.error_code,
    )


def build_exports_router(
    exports: CatalogExports, transactions: Transactions, ports: PortDirectory
) -> APIRouter:
    """The supplier's export jobs."""
    router = APIRouter(prefix="/v1/catalog", tags=["catalog"])
    dependency = require_prices(transactions, ports)

    @router.post("/exports", status_code=202)
    async def create_export(
        body: ExportIn, access: Annotated[AccountAccess, Depends(dependency)]
    ) -> ExportOut:
        """Queue the file; the worker writes it and the status answers the link."""
        facts = await exports.create(
            access.account_id,
            access.user_id,
            ExportDraft(
                scope=body.scope,
                export_format=body.format,
                fields=tuple(body.fields),
                keys=tuple(body.keys),
                offers=tuple(body.offers),
                filters=body.filters,
            ),
        )
        return export_out(facts)

    @router.get("/exports/{export_id}")
    async def read_export(
        export_id: UUID, access: Annotated[AccountAccess, Depends(dependency)]
    ) -> ExportOut:
        """The job's state, its size and a 15-minute download link when ready."""
        return export_out(await exports.status(access.account_id, access.user_id, export_id))

    return router
