"""A person's complaints (`/v1/complaints`, moderation plan)."""

from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.complaints.application.complaints import Complaints
from gorbusha.features.complaints.application.facts import ComplaintDraft, IncomingFile
from gorbusha.features.complaints.channels.http.access import ComplaintAccess, require_complaints
from gorbusha.features.complaints.channels.http.views import (
    ComplaintDetailOut,
    ComplaintOut,
    complaint_out,
    detail_out,
)


def build_tickets_router(
    complaints: Complaints, transactions: HomeTransactions, ports: PortDirectory
) -> APIRouter:
    """File, list and read the account's own complaints."""
    router = APIRouter(prefix="/v1/complaints", tags=["complaints"])
    access = require_complaints(transactions, ports)

    @router.post("", status_code=HTTPStatus.CREATED)
    async def create_complaint(
        who: Annotated[ComplaintAccess, Depends(access)], request: Request
    ) -> ComplaintDetailOut:
        """File a complaint with its reason, description and evidence."""
        fields, files = await _form(request)
        target = _uuid(fields.get("target_id", ""))
        detail = await complaints.create(
            who.home,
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
        return [
            complaint_out(item)
            for item in await complaints.list(who.home, who.account_id)
        ]

    @router.get("/{complaint_id}")
    async def get_complaint(
        who: Annotated[ComplaintAccess, Depends(access)], complaint_id: UUID
    ) -> ComplaintDetailOut:
        """One complaint of the account with the visible history."""
        return detail_out(
            await complaints.get(who.home, who.account_id, complaint_id)
        )

    return router


async def _form(request: Request) -> tuple[dict[str, str], list[IncomingFile]]:
    form = await request.form()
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
