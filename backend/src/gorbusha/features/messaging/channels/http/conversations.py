"""Conversations (`/v1/conversations`, G4.2)."""

from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.messaging.application.conversation_models import Actor, ConversationQuery
from gorbusha.features.messaging.application.conversations import Conversations
from gorbusha.features.messaging.application.receipts import Receipts
from gorbusha.features.messaging.channels.http.access import MessagingAccess, require_member
from gorbusha.features.messaging.channels.http.out import ConversationOut, conversation_out


class CreateConversationIn(BaseModel):
    """The other account of a direct conversation."""

    model_config = ConfigDict(extra="forbid")

    counterpart_account_id: UUID | None = None
    supplier_id: UUID | None = None


class UpdateConversationIn(BaseModel):
    """Pin or hide a conversation in this account's list."""

    model_config = ConfigDict(extra="forbid")

    pinned: bool | None = None
    hidden: bool | None = None


class ReadIn(BaseModel):
    """How far the person has read."""

    model_config = ConfigDict(extra="forbid")

    seq: Annotated[int, Field(ge=0)]


class ConversationPageOut(BaseModel):
    items: list[ConversationOut]
    next_cursor: str | None = None


def _actor(access: MessagingAccess) -> Actor:
    return Actor(access.account_id, access.user_id, access.kind)


def build_conversations_router(
    conversations: Conversations, transactions: Transactions, ports: PortDirectory
) -> APIRouter:
    """List, open and update the account's conversations."""
    router = APIRouter(prefix="/v1/conversations", tags=["messaging"])
    dependency = require_member(transactions, ports)

    @router.get("")
    async def list_conversations(
        access: Annotated[MessagingAccess, Depends(dependency)],
        q: Annotated[str | None, Query(max_length=200)] = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 100,
        cursor: Annotated[str | None, Query(max_length=256)] = None,
    ) -> ConversationPageOut:
        """The account's conversations, pinned first and newest message first."""
        page = await conversations.page(_actor(access), ConversationQuery(q, limit, cursor))
        return ConversationPageOut(
            items=[conversation_out(item) for item in page.items], next_cursor=page.next_cursor
        )

    @router.post("", status_code=HTTPStatus.CREATED)
    async def create_conversation(
        access: Annotated[MessagingAccess, Depends(dependency)], body: CreateConversationIn
    ) -> ConversationOut:
        """Open the direct conversation with the other side; a repeat returns the same one."""
        target = body.counterpart_account_id or body.supplier_id
        if target is None or (
            body.counterpart_account_id is not None and body.supplier_id is not None
        ):
            raise AppError("counterpart_required", HTTPStatus.UNPROCESSABLE_ENTITY)
        return conversation_out(await conversations.create(_actor(access), target))

    @router.get("/{conversation_id}")
    async def read_conversation(
        access: Annotated[MessagingAccess, Depends(dependency)], conversation_id: UUID
    ) -> ConversationOut:
        """One conversation of the account; a foreign one is 404."""
        return conversation_out(await conversations.get(_actor(access), conversation_id))

    @router.patch("/{conversation_id}")
    async def update_conversation(
        access: Annotated[MessagingAccess, Depends(dependency)],
        conversation_id: UUID,
        body: UpdateConversationIn,
    ) -> ConversationOut:
        """Pin, hide or restore the conversation in this account's list."""
        return conversation_out(
            await conversations.update(
                _actor(access), conversation_id, pinned=body.pinned, hidden=body.hidden
            )
        )

    return router


def build_conversation_state_router(
    conversations: Conversations,
    receipts: Receipts,
    transactions: Transactions,
    ports: PortDirectory,
) -> APIRouter:
    """Read receipts and blocks of one conversation."""
    router = APIRouter(prefix="/v1/conversations", tags=["messaging"])
    dependency = require_member(transactions, ports)

    @router.post("/{conversation_id}/read", status_code=HTTPStatus.NO_CONTENT)
    async def mark_read(
        access: Annotated[MessagingAccess, Depends(dependency)],
        conversation_id: UUID,
        body: ReadIn,
    ) -> Response:
        """Mark the conversation read up to a sequence number."""
        await receipts.read(_actor(access), conversation_id, body.seq)
        return Response(status_code=HTTPStatus.NO_CONTENT)

    @router.post("/{conversation_id}/block")
    async def block(
        access: Annotated[MessagingAccess, Depends(dependency)], conversation_id: UUID
    ) -> ConversationOut:
        """Block the counterpart; neither side may send while the block stands."""
        return conversation_out(
            await conversations.block(_actor(access), conversation_id, blocked=True)
        )

    @router.delete("/{conversation_id}/block")
    async def unblock(
        access: Annotated[MessagingAccess, Depends(dependency)], conversation_id: UUID
    ) -> ConversationOut:
        """Lift this account's block."""
        return conversation_out(
            await conversations.block(_actor(access), conversation_id, blocked=False)
        )

    return router
