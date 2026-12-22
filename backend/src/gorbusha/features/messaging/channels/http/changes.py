"""What changed in a conversation while a client was away (`.../messages/changes`, ADR 0112)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.messaging.application.conversation_models import Actor
from gorbusha.features.messaging.application.message_changes import MessageChanges
from gorbusha.features.messaging.channels.http.access import MessagingAccess, require_member
from gorbusha.features.messaging.channels.http.out import ConversationMessageOut, message_out


class MessageChangesOut(BaseModel):
    """Messages to add or replace and messages to remove, in the order of the changes."""

    items: list[ConversationMessageOut]
    deleted: list[UUID]
    revision: int = Field(description="Ask for the changes after this revision next.")
    more: bool = Field(description="Another page is waiting after `revision`.")


def build_changes_router(
    changes: MessageChanges, transactions: Transactions, ports: PortDirectory
) -> APIRouter:
    """The conversation's change feed, for a client that was offline."""
    router = APIRouter(prefix="/v1/conversations/{conversation_id}/messages", tags=["messaging"])
    dependency = require_member(transactions, ports)

    @router.get("/changes")
    async def list_message_changes(
        access: Annotated[MessagingAccess, Depends(dependency)],
        conversation_id: UUID,
        after_revision: Annotated[int, Query(ge=0)],
        limit: Annotated[int, Query(ge=1, le=100)] = 100,
    ) -> MessageChangesOut:
        """New, edited, reacted-to and deleted messages after a revision."""
        actor = Actor(access.account_id, access.user_id, access.kind)
        facts = await changes.after(actor, conversation_id, after_revision, limit)
        return MessageChangesOut(
            items=[message_out(item) for item in facts.items],
            deleted=list(facts.deleted),
            revision=facts.revision,
            more=facts.more,
        )

    return router
