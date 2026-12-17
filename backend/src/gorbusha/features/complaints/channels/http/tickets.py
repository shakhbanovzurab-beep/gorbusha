"""A person's complaints (`/v1/complaints`, moderation plan)."""

from datetime import timedelta
from http import HTTPStatus
from typing import Annotated, Final
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kv.rate_limits import RateLimit, RateLimiter
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.web.rate_limit import rate_limited
from gorbusha.features.complaints.application.complaints import Complaints
from gorbusha.features.complaints.application.facts import ComplaintDraft, IncomingFile
from gorbusha.features.complaints.channels.http.access import ComplaintAccess, require_complaints
from gorbusha.features.complaints.channels.http.views import (
    ComplaintDetailOut,
    ComplaintOut,
    complaint_out,
    detail_out,
)

CREATE_LIMIT: Final = RateLimit("complaints.create", 30, timedelta(minutes=1), 30)


def build_tickets_router(
    complaints: Complaints,
    transactions: Transactions,
    ports: PortDirectory,
    limiter: RateLimiter | None = None,
) -> APIRouter:
    """File, list and read the account's own complaints."""
    router = APIRouter(prefix="/v1/complaints", tags=["complaints"])
    access = require_complaints(transactions, ports)
    create_limits = [Depends(rate_limited(limiter, CREATE_LIMIT))] if limiter is not None else []

    @router.post("", status_code=HTTPStatus.CREATED, dependencies=create_limits)
    async def create_complaint(
        who: Annotated[ComplaintAccess, Depends(access)], request: Request
    ) -> ComplaintDetailOut:
        """File a complaint with its reason, description and evidence."""
        fields, files = await _form(request)
        target = _uuid(fields.get("target_id", ""))
        detail = await complaints.create(
            who.account_id,
            who.user_id,
            ComplaintDraft(
                target_type=fields.get("target_type", ""),
                target_id=target,
                reason=fields.get("reason", ""),
                description=fields.get("description", ""),
                files=tuple(files),
            ),
        )
        return detail_out(detail)

    @router.get("")
    async def list_complaints(
        who: Annotated[ComplaintAccess, Depends(access)],
    ) -> list[ComplaintOut]:
        """The account's complaints, newest first."""
        return [complaint_out(item) for item in await complaints.list(who.account_id)]

    @router.get("/{complaint_id}")
    async def get_complaint(
        who: Annotated[ComplaintAccess, Depends(access)], complaint_id: UUID
    ) -> ComplaintDetailOut:
        """One complaint of the account with the visible history."""
        return detail_out(await complaints.get(who.account_id, complaint_id))

    return router


async def _form(request: Request) -> tuple[dict[str, str], list[IncomingFile]]:
    form = await request.form(max_files=20, max_fields=50, max_part_size=10 * 1024 * 1024)
    fields: dict[str, str] = {}
    files: list[IncomingFile] = []
    for key, value in form.multi_items():
        if hasattr(value, "read") and hasattr(value, "filename"):
            files.append(
                IncomingFile(
                    name=str(getattr(value, "filename", None) or "file"),
                    content_type=str(
                        getattr(value, "content_type", None) or "application/octet-stream"
                    ),
                    body=await value.read(),
                )
            )
        else:
            fields[key] = str(value)
    return fields, files


def _uuid(value: str) -> UUID:
    try:
        return UUID(value)
    except ValueError as error:
        raise AppError("complaint_target_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
