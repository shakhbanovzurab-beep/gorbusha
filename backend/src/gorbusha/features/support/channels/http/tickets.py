"""The person's support routes (`/v1/support/*`, G7.2)."""

from datetime import timedelta
from http import HTTPStatus
from typing import Annotated, Final, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kv.rate_limits import RateLimit, RateLimiter
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.web.rate_limit import rate_limited
from gorbusha.features.support.application.facts import (
    IncomingFile,
    ReplyDraft,
    TicketDraft,
    TicketUpdate,
)
from gorbusha.features.support.application.tickets import TicketQuery, Tickets
from gorbusha.features.support.channels.http.access import SupportAccess, require_support
from gorbusha.features.support.channels.http.forms import reply_body, ticket_body
from gorbusha.features.support.channels.http.views import (
    SupportTicketDetailOut,
    SupportTicketsPageOut,
    detail_out,
    ticket_out,
)
from gorbusha.features.support.domain.tickets import Category

CREATE_LIMIT: Final = RateLimit("support.ticket_create", 30, timedelta(minutes=1), 30)
REPLY_LIMIT: Final = RateLimit("support.ticket_reply", 60, timedelta(minutes=1), 60)


class TicketPatch(BaseModel):
    """What the person may change on a ticket."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["open", "resolved"] | None = None
    rating: Literal["good", "bad"] | None = None
    unread: bool | None = None


def build_tickets_router(
    tickets: Tickets,
    transactions: Transactions,
    ports: PortDirectory,
    limiter: RateLimiter | None = None,
) -> APIRouter:
    """The person's list, new ticket, thread, reply and status."""
    router = APIRouter(prefix="/v1/support", tags=["support"])
    access = require_support(transactions, ports)
    create_limits = [Depends(rate_limited(limiter, CREATE_LIMIT))] if limiter is not None else []
    reply_limits = [Depends(rate_limited(limiter, REPLY_LIMIT))] if limiter is not None else []

    @router.get("/tickets")
    async def list_tickets(
        who: Annotated[SupportAccess, Depends(access)],
        status: Literal["all", "open", "resolved"] = "all",
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
        cursor: Annotated[str | None, Query(max_length=512)] = None,
    ) -> SupportTicketsPageOut:
        """The account's tickets, newest first."""
        rows, next_cursor = await tickets.list(
            who.account_id, TicketQuery(status=status, limit=limit, cursor=cursor)
        )
        return SupportTicketsPageOut(
            items=[ticket_out(row) for row in rows], next_cursor=next_cursor
        )

    @router.post(
        "/tickets", status_code=201, openapi_extra=ticket_body(), dependencies=create_limits
    )
    async def open_ticket(
        who: Annotated[SupportAccess, Depends(access)], request: Request
    ) -> SupportTicketDetailOut:
        """Open a ticket with its first message; support acknowledges it."""
        fields, files = await _form(request)
        detail = await tickets.create(
            who.account_id,
            who.user_id,
            TicketDraft(
                _text(fields, "subject"),
                _category(fields),
                _text(fields, "body"),
                tuple(files),
            ),
        )
        return detail_out(detail)

    @router.get("/tickets/{ticket_id}")
    async def read_ticket(
        who: Annotated[SupportAccess, Depends(access)], ticket_id: UUID
    ) -> SupportTicketDetailOut:
        """One ticket of the account; reading marks support's answer read."""
        return detail_out(await tickets.get(who.account_id, ticket_id))

    @router.post(
        "/tickets/{ticket_id}/messages", openapi_extra=reply_body(), dependencies=reply_limits
    )
    async def reply(
        who: Annotated[SupportAccess, Depends(access)], ticket_id: UUID, request: Request
    ) -> SupportTicketDetailOut:
        """Reply in the thread; a resolved ticket reopens."""
        fields, files = await _form(request)
        detail = await tickets.reply(
            who.account_id,
            who.user_id,
            ticket_id,
            ReplyDraft(body=_text(fields, "body"), files=tuple(files)),
        )
        return detail_out(detail)

    @router.patch("/tickets/{ticket_id}")
    async def update_ticket(
        who: Annotated[SupportAccess, Depends(access)], ticket_id: UUID, body: TicketPatch
    ) -> SupportTicketDetailOut:
        """Resolve or reopen, rate once, mark read or unread."""
        patch = TicketUpdate(status=body.status, rating=body.rating, unread=body.unread)
        return detail_out(await tickets.update(who.account_id, ticket_id, patch))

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


def _text(fields: dict[str, str], name: str) -> str:
    value = fields.get(name, "").strip()
    if not value:
        raise AppError("ticket_form_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    return value


def _category(fields: dict[str, str]) -> str:
    try:
        return Category(fields.get("category", "")).value
    except ValueError:
        raise AppError("ticket_form_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from None
