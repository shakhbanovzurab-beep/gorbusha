"""What the operator inbox shows of a ticket, and the filters over all of them (G7.3)."""

from dataclasses import dataclass
from typing import Any

from sqlalchemy.sql import Select

from gorbusha.core.db.search import fields_condition
from gorbusha.features.support.application.facts import ConversationFacts
from gorbusha.features.support.domain.tickets import TicketStatus
from gorbusha.features.support.infrastructure.records import Ticket


@dataclass(frozen=True, slots=True)
class OperatorQuery:
    """The inbox filters."""

    status: str = "all"
    assignee: str | None = None
    priority: str | None = None
    query: str | None = None


def filtered(
    statement: Select[Any], query: OperatorQuery, status: str | None = None
) -> Select[Any]:
    """The statement with the inbox's filters; a given status replaces the query's."""
    wanted = query.status if status is None else status
    if wanted == "open":
        statement = statement.where(Ticket.status == TicketStatus.OPEN)
    elif wanted == "pending":
        statement = statement.where(Ticket.status == TicketStatus.AWAITING_YOU)
    elif wanted == "resolved":
        statement = statement.where(Ticket.status == TicketStatus.RESOLVED)
    if query.assignee is not None:
        statement = statement.where(Ticket.assignee_id == query.assignee)
    if query.priority is not None:
        statement = statement.where(Ticket.priority == query.priority)
    term = (query.query or "").strip()
    if term:
        statement = statement.where(
            fields_condition([Ticket.subject, Ticket.account_name, Ticket.account_email], term)
        )
    return statement


def conversation_facts(row: Ticket) -> ConversationFacts:
    """The ticket as the operator inbox shows it."""
    return ConversationFacts(
        id=row.id,
        number=row.number,
        subject=row.subject,
        user_id=row.opened_by,
        user_name=row.account_name,
        user_email=row.account_email,
        user_plan=row.account_plan,
        channel=row.channel,
        status=_admin_status(row.status),
        priority=row.priority,
        assignee=row.assignee_id,
        unread_count=row.operator_unread,
        last_message=row.last_message,
        last_author=row.last_author,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _admin_status(status: str) -> str:
    return {
        TicketStatus.OPEN.value: "open",
        TicketStatus.AWAITING_YOU.value: "pending",
        TicketStatus.RESOLVED.value: "resolved",
    }.get(status, "open")
