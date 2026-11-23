"""Leo's `support` toolset: the account's tickets (G8.7).

One read of the thread account's support tickets. The account comes from the thread, so a
question asked in one account never reads another's tickets.
"""

from datetime import datetime, timedelta
from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.features.support.application.tickets import TicketQuery, Tickets

TOOLSET: Final = "support"
BUDGET: Final = 3_000


class Strict(BaseModel):
    """Arguments the model sends: a field the schema lacks is refused."""

    model_config = {"extra": "forbid"}


class ListTickets(Strict):
    """Which tickets to list."""

    status: Literal["all", "open", "resolved"] = Field(
        default="open", description="Open tickets, resolved tickets or every one."
    )
    limit: int = Field(default=10, ge=1, le=20, description="How many tickets to return.")


class FoundTicket(BaseModel):
    """One support ticket of the account."""

    id: UUID = Field(description="The ticket's id.")
    number: int = Field(description="The ticket's number.")
    subject: str = Field(description="The ticket's subject.")
    category: str = Field(description="What the ticket is about.")
    status: str = Field(description="Open or resolved.")
    unread: bool = Field(description="Whether support answered and nobody read it yet.")
    updated_at: datetime = Field(description="When the ticket last changed.")


class FoundTickets(BaseModel):
    """The tickets found, with more of them behind the limit."""

    tickets: list[FoundTicket] = Field(description="The tickets, most recently changed first.")
    more: bool = Field(description="Whether the account has more tickets in this status.")


LIST_TICKETS: Final = ToolSpec(
    name="support.list_tickets",
    toolset=TOOLSET,
    description=(
        "List the account's support tickets: their numbers, subjects, categories, statuses "
        "and whether support answered unread. Use it when the person asks about their "
        "support requests or what support has answered."
    ),
    input=ListTickets,
    output=FoundTickets,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=5),
)
SUPPORT_TOOLS: Final = (LIST_TICKETS,)


def support_tools(
    tickets: Tickets,
) -> tuple[ReadTool[ListTickets, FoundTickets], ...]:
    """The bound support read of Leo's `support` toolset."""

    async def list_tickets(
        arguments: ListTickets, context: ToolContext
    ) -> ToolResult[FoundTickets]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        rows, cursor = await tickets.list(
            context.scope.home,
            org,
            TicketQuery(status=arguments.status, limit=arguments.limit),
        )
        return ToolResult(
            FoundTickets(
                tickets=[
                    FoundTicket(
                        id=row.id,
                        number=row.number,
                        subject=row.subject,
                        category=row.category,
                        status=row.status,
                        unread=row.unread,
                        updated_at=row.updated_at,
                    )
                    for row in rows
                ],
                more=cursor is not None,
            )
        )

    return (ReadTool(LIST_TICKETS, list_tickets),)
