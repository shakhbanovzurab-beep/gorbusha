"""One-use WebSocket tickets (`POST /v1/ws/tickets`, G4.4)."""

from http import HTTPStatus
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header
from pydantic import BaseModel, ConfigDict

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import (
    BEARER,
    Principal,
    bearer_principal,
)
from gorbusha.features.messaging.application.tickets import (
    TICKET_TTL,
    Tickets,
    TicketUnavailableError,
)


class TicketIn(BaseModel):
    """What the ticket is for."""

    model_config = ConfigDict(extra="forbid")

    purpose: Literal["messaging"] = "messaging"


class TicketOut(BaseModel):
    """The ticket and its life in seconds."""

    ticket: str
    expires_in: int


def build_tickets_router(tickets: Tickets, ports: PortDirectory) -> APIRouter:
    """Issue the cabinet's one-use gateway ticket."""
    router = APIRouter(prefix="/v1/ws", tags=["messaging"])
    signed_in = bearer_principal(ports)

    @router.post("/tickets")
    async def issue_ticket(
        principal: Annotated[Principal, Depends(signed_in)],
        body: TicketIn,
        authorization: Annotated[str | None, Header()] = None,
    ) -> TicketOut:
        """A ticket for the messaging socket; it works once and lives a minute."""
        del body
        header = authorization or ""
        token = header.removeprefix(BEARER)
        if not header.startswith(BEARER) or not token:
            raise AppError("unauthorized", HTTPStatus.UNAUTHORIZED)
        try:
            ticket = await tickets.issue(token)
        except TicketUnavailableError as error:
            raise AppError("ticket_unavailable", HTTPStatus.SERVICE_UNAVAILABLE) from error
        del principal
        return TicketOut(ticket=ticket, expires_in=TICKET_TTL)

    return router
