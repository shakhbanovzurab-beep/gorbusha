"""The operator's support inbox (`/v1/admin/support/*`, G7.3)."""

from http import HTTPStatus
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import require_admin
from gorbusha.features.support.application.facts import IncomingFile
from gorbusha.features.support.application.operator import (
    OPERATOR_ID,
    OperatorChange,
    OperatorMessage,
    OperatorQuery,
    OperatorTickets,
)
from gorbusha.features.support.channels.http.forms import operator_body
from gorbusha.features.support.channels.http.operator_views import (
    SupportCannedRepliesOut,
    SupportConversationDetailOut,
    SupportConversationsOut,
    canned_out,
    conversations_out,
    detail_out,
)


class ConversationPatch(BaseModel):
    """What the operator may change."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["open", "pending", "resolved"] | None = None
    assignee: str | None = None
    priority: Literal["low", "normal", "high", "urgent"] | None = None


def build_operator_router(tickets: OperatorTickets, ports: PortDirectory) -> APIRouter:
    """The one inbox over both homes, behind the admin session."""
    router = APIRouter(
        prefix="/v1/admin/support",
        tags=["support", "admin"],
        dependencies=[Depends(require_admin(ports))],
    )

    @router.get("/conversations")
    async def conversations(
        *,
        status: Literal["open", "pending", "resolved", "all"] = "all",
        assignee: Annotated[str | None, Query(max_length=64)] = None,
        mine: bool = False,
        priority: Annotated[str | None, Query(max_length=16)] = None,
        q: Annotated[str | None, Query(max_length=120)] = None,
    ) -> SupportConversationsOut:
        """Every ticket of both homes with per-status counts."""
        page = await tickets.list(
            OperatorQuery(
                status=status,
                assignee=OPERATOR_ID if mine else assignee,
                priority=priority,
                query=q,
            )
        )
        return conversations_out(page)

    @router.get("/conversations/{ticket_id}")
    async def conversation(ticket_id: UUID) -> SupportConversationDetailOut:
        """One ticket with its notes, the user's profile and earlier tickets."""
        return detail_out(await tickets.detail(ticket_id))

    @router.patch("/conversations/{ticket_id}")
    async def update_conversation(
        ticket_id: UUID, body: ConversationPatch
    ) -> SupportConversationDetailOut:
        """Move the status, assign the ticket or change its priority."""
        home = await tickets.find_home(ticket_id)
        change = OperatorChange(status=body.status, priority=body.priority)
        if "assignee" in body.model_fields_set:
            change = OperatorChange(
                status=change.status,
                priority=change.priority,
                assignee=body.assignee or "",
            )
        return detail_out(await tickets.update(home, ticket_id, change))

    @router.post("/conversations/{ticket_id}/messages", openapi_extra=operator_body())
    async def send_message(ticket_id: UUID, request: Request) -> SupportConversationDetailOut:
        """Reply to the person or keep an internal note."""
        fields, files = await _form(request)
        home = await tickets.find_home(ticket_id)
        return detail_out(
            await tickets.reply(
                home,
                ticket_id,
                OperatorMessage(
                    body=_text(fields, "body"),
                    internal=fields.get("internal", "").lower() in {"1", "true", "on", "yes"},
                    files=tuple(files),
                ),
            )
        )

    @router.get("/canned-replies")
    async def canned() -> SupportCannedRepliesOut:
        """The saved answers."""
        return canned_out(await tickets.canned())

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


def _text(fields: dict[str, str], name: str) -> str:
    value = fields.get(name, "").strip()
    if not value:
        raise AppError("support_form_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    return value
