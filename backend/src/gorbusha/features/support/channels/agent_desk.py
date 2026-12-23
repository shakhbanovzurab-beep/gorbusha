"""The administrator's Leo works the support inbox (ADR 0098 LO-D6).

`support_desk.tickets` lists every account's tickets by status, priority and words;
`support_desk.ticket` reads one — its thread, internal notes and the person's earlier tickets —
and marks it read for the operator, as opening it in the panel does. The person's words come
labelled as text another party wrote. `admin.reply_ticket` answers the person or keeps an
internal note: an answer reaches the person and cannot be taken back, so it waits for the
operator's approval on a card that shows its text.
"""

from datetime import datetime, timedelta
from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, Field, JsonValue

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.operator import operator_only, operator_wording
from gorbusha.core.agent_tools.provenance import Provenance
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.idempotency.operator_writes import OperatorWrite, Planned
from gorbusha.core.kernel.errors import AppError
from gorbusha.features.support.application.facts import ConversationFacts
from gorbusha.features.support.application.operator import OperatorMessage, OperatorTickets
from gorbusha.features.support.application.operator_query import OperatorQuery
from gorbusha.features.support.domain.tickets import MAX_BODY, Priority

TOOLSET: Final = "support_desk"
NOTE: Final = "note"


class TicketsIn(BaseModel):
    model_config = {"extra": "forbid"}

    status: Literal["all", "open", "pending", "resolved"] = Field(
        default="open", description="Which tickets: open, pending, resolved or all."
    )
    priority: Priority | None = Field(default=None, description="Only this priority.")
    query: str = Field(default="", max_length=120, description="Words of a subject or person.")
    limit: int = Field(default=30, ge=1, le=100, description="How many tickets, newest first.")


class TicketOut(BaseModel):
    id: UUID = Field(description="The ticket.")
    number: int = Field(description="Its number.")
    subject: str = Field(description="Its subject.")
    person_id: UUID = Field(description="Who opened it.")
    person: str = Field(description="Their name.")
    status: str = Field(description="Its status.")
    priority: str = Field(description="Its priority.")
    unread: int = Field(description="Messages the operator has not read.")
    updated_at: datetime = Field(description="When it last changed.")


class TicketsOut(BaseModel):
    tickets: list[TicketOut] = Field(description="Newest first.")
    counts: dict[str, int] = Field(description="Tickets per status.")


class TicketIn(BaseModel):
    model_config = {"extra": "forbid"}

    ticket_id: UUID = Field(description="The ticket, as support_desk.tickets lists it.")


class EntryOut(BaseModel):
    at: datetime = Field(description="When it was written.")
    author: str = Field(description="you (the person), support or system.")
    kind: str = Field(description="reply, or note (internal, the person never sees it).")
    text: str = Field(description="What was written.")


class TicketReadOut(BaseModel):
    ticket: TicketOut = Field(description="The ticket.")
    messages: list[EntryOut] = Field(description="Its thread, oldest first.")
    earlier: list[str] = Field(description="The person's earlier tickets: number and subject.")


class ReplyIn(BaseModel):
    model_config = {"extra": "forbid"}

    ticket_id: UUID = Field(description="The ticket to answer.")
    text: str = Field(min_length=1, max_length=MAX_BODY, description="The answer's text.")
    kind: Literal["reply", "note"] = Field(
        default="reply", description="reply reaches the person; note stays internal."
    )


class Replied(BaseModel):
    ticket_id: UUID = Field(description="The ticket.")
    status: str = Field(description="Its status after the answer.")


TICKETS: Final = ToolSpec(
    name=f"{TOOLSET}.tickets", toolset=TOOLSET,
    description=(
        "List the support inbox: every account's tickets by status, priority and words, with "
        "the counts per status."
    ),
    input=TicketsIn, output=TicketsOut, effect=ToolEffect.READ, result_budget=4_000,
    timeout=timedelta(seconds=15), operator=True, mcp=False,
)  # fmt: skip
TICKET: Final = ToolSpec(
    name=f"{TOOLSET}.ticket", toolset=TOOLSET,
    description=(
        "Read a support ticket: its thread with internal notes and the person's earlier "
        "tickets. It is marked read for the operator."
    ),
    input=TicketIn, output=TicketReadOut, effect=ToolEffect.READ,
    provenance=Provenance.MESSAGE_FOREIGN, result_budget=8_000,
    timeout=timedelta(seconds=15), operator=True, mcp=False,
)  # fmt: skip
REPLY_WORDING: Final = operator_wording("agent.admin.reply_ticket", {
    "en": "Answer a support ticket", "ru": "Ответить в обращении",
    "de": "Supportanfrage beantworten", "fr": "Répondre au ticket", "es": "Responder al ticket",
    "it": "Rispondi al ticket", "pt-BR": "Responder ao chamado", "nl": "Ticket beantwoorden",
    "tr": "Talebi yanıtla", "ar": "الرد على التذكرة", "hi": "टिकट का जवाब दें",
    "id": "Balas tiket", "ja": "問い合わせに返信", "ko": "문의에 답변", "vi": "Trả lời yêu cầu",
    "zh-Hant": "回覆支援單",
}, text=True)  # fmt: skip
REPLY_TICKET: Final = ToolSpec(
    name="admin.reply_ticket", toolset=TOOLSET,
    description=(
        "Answer a support ticket: a reply reaches the person and waits on them; a note stays "
        "internal. Waits for the operator's approval on a card with the text."
    ),
    input=ReplyIn, output=Replied, effect=ToolEffect.WRITE,
    reversibility=Reversibility.IRREVERSIBLE, result_budget=300,
    timeout=timedelta(seconds=30), previews=(REPLY_WORDING,), operator=True, mcp=False,
)  # fmt: skip
SUPPORT_DESK_TOOLS: Final = (TICKETS, TICKET, REPLY_TICKET)


def _ticket(item: ConversationFacts) -> TicketOut:
    return TicketOut(
        id=item.id, number=item.number, subject=item.subject, person_id=item.user_id,
        person=item.user_name, status=item.status, priority=item.priority,
        unread=item.unread_count, updated_at=item.updated_at,
    )  # fmt: skip


class _Desk:
    def __init__(self, tickets: OperatorTickets) -> None:
        self._tickets = tickets

    async def tickets(self, arguments: TicketsIn, context: ToolContext) -> ToolResult[TicketsOut]:
        del context
        query = OperatorQuery(
            status=arguments.status,
            priority=None if arguments.priority is None else arguments.priority.value,
            query=arguments.query or None,
        )
        page = await self._tickets.list(query)
        found = [_ticket(item) for item in page.items[: arguments.limit]]
        return ToolResult(TicketsOut(tickets=found, counts=dict(page.counts)))

    async def ticket(self, arguments: TicketIn, context: ToolContext) -> ToolResult[TicketReadOut]:
        del context
        try:
            detail = await self._tickets.detail(arguments.ticket_id)
        except AppError:
            return ToolResult.failed(ToolErrorCode.NOT_FOUND)
        return ToolResult(
            TicketReadOut(
                ticket=_ticket(detail.conversation),
                messages=[
                    EntryOut(at=item.created_at, author=item.author, kind=item.kind, text=item.body)
                    for item in detail.messages
                ],
                earlier=[f"#{item.number} {item.subject}" for item in detail.past],
            )
        )

    async def describe(self, arguments: ReplyIn) -> Planned:
        detail = await self._tickets.detail(arguments.ticket_id)
        ticket = detail.conversation
        return Planned(
            (str(ticket.id),), f"#{ticket.number} {ticket.subject} — {ticket.user_name}",
            arguments.kind, {"ticket_id": str(ticket.id), "kind": arguments.kind},
            text=arguments.text,
        )  # fmt: skip

    async def act(self, data: dict[str, JsonValue]) -> Replied:
        ticket_id = UUID(str(data["ticket_id"]))
        message = OperatorMessage(body=str(data["text"]), internal=data["kind"] == NOTE)
        detail = await self._tickets.reply(ticket_id, message)
        return Replied(ticket_id=ticket_id, status=detail.conversation.status)


def support_desk_tools(
    tickets: OperatorTickets, ledger: tuple[Transactions, ActionItems]
) -> tuple[AgentTool, ...]:
    """The operator's support inbox: list, read and answer on a card."""
    desk = _Desk(tickets)
    return (
        ReadTool(TICKETS, operator_only(desk.tickets)),
        ReadTool(TICKET, operator_only(desk.ticket)),
        OperatorWrite(REPLY_TICKET, (desk.describe, desk.act), ledger).tool(),
    )
