"""The operator's complaint queue (`/v1/admin/complaints`, moderation plan)."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.complaints.application.admin import AdminComplaints
from gorbusha.features.complaints.application.facts import (
    AdminQuery,
    HistoryEntry,
    Sanction,
    StatusChange,
)
from gorbusha.features.complaints.channels.http.views import (
    AdminComplaintDetailOut,
    ComplaintPageOut,
    admin_detail_out,
    complaint_out,
)
from gorbusha.features.identity.contracts import require_admin


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ComplaintStatusIn(Strict):
    """The status and the resolution the admin sets."""

    status: Literal["new", "reviewing", "confirmed", "rejected", "closed"]
    resolution: str | None = Field(default=None, max_length=5000)


class ComplaintHistoryIn(Strict):
    """A note, a request for details or a warning."""

    kind: Literal["comment", "request_info", "warning"]
    body: str = Field(min_length=1, max_length=5000)


class ComplaintSanctionIn(Strict):
    """A temporary restriction, a block or its reversal."""

    kind: Literal["restrict", "block", "unblock"]
    reason: str = Field(min_length=1, max_length=500)


def build_admin_router(complaints: AdminComplaints, ports: PortDirectory) -> APIRouter:
    """Every complaint of both homes, behind the admin session."""
    router = APIRouter(
        prefix="/v1/admin/complaints",
        tags=["complaints", "admin"],
        dependencies=[Depends(require_admin(ports))],
    )

    @router.get("")
    async def list_complaints(
        status: Literal["new", "reviewing", "confirmed", "rejected", "closed", "all"] = "all",
        target_type: Literal["supplier", "store"] | None = None,
        q: Annotated[str | None, Query(max_length=120)] = None,
    ) -> ComplaintPageOut:
        """All matching complaints with per-status counts."""
        page = await complaints.list(
            AdminQuery(status=status, target_type=target_type, query=q)
        )
        return ComplaintPageOut(
            items=[complaint_out(item) for item in page.items],
            counts=page.counts,
        )

    @router.get("/{complaint_id}")
    async def complaint(complaint_id: UUID) -> AdminComplaintDetailOut:
        """One complaint with its events, evidence and the target's history."""
        return admin_detail_out(await complaints.detail(complaint_id))

    @router.patch("/{complaint_id}")
    async def change_status(
        complaint_id: UUID, body: ComplaintStatusIn
    ) -> AdminComplaintDetailOut:
        """Move the status and tell the reporter."""
        return admin_detail_out(
            await complaints.change_status(
                complaint_id, StatusChange(body.status, body.resolution)
            )
        )

    @router.post("/{complaint_id}/events")
    async def add_event(
        complaint_id: UUID, body: ComplaintHistoryIn
    ) -> AdminComplaintDetailOut:
        """Keep an internal note, request details or warn the reported account."""
        return admin_detail_out(
            await complaints.history(complaint_id, HistoryEntry(body.kind, body.body))
        )

    @router.post("/{complaint_id}/sanctions")
    async def sanction(
        complaint_id: UUID, body: ComplaintSanctionIn
    ) -> AdminComplaintDetailOut:
        """Pause, block or reinstate the reported account."""
        return admin_detail_out(
            await complaints.sanction(complaint_id, Sanction(body.kind, body.reason))
        )

    return router
