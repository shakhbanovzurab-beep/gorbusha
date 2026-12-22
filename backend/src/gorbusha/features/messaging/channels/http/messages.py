"""A conversation's messages (`/v1/conversations/{id}/messages*`, G4.2)."""

from datetime import datetime
from http import HTTPStatus
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.messaging.application.conversation_models import Actor
from gorbusha.features.messaging.application.conversations import Conversations
from gorbusha.features.messaging.application.message_files import (
    AttachmentSource,
    FromFile,
    FromUpload,
)
from gorbusha.features.messaging.application.message_sending import IncomingMessage
from gorbusha.features.messaging.application.messages import (
    MessagePage,
    Messages,
)
from gorbusha.features.messaging.channels.http.access import MessagingAccess, require_member
from gorbusha.features.messaging.channels.http.out import (
    ConversationMessageOut,
    ConversationOut,
    MessagePageOut,
    conversation_out,
    message_out,
    page_out,
)
from gorbusha.features.messaging.domain.messages import MessageKind


class UploadSourceIn(BaseModel):
    """The sender's ready `message_attachment` upload."""

    model_config = ConfigDict(extra="forbid")

    upload_id: UUID


class FileSourceIn(BaseModel):
    """A File Manager file the sender may read, held on its object."""

    model_config = ConfigDict(extra="forbid")

    file_id: UUID


class MessageCreateIn(BaseModel):
    """One send; a repeated `client_id` makes the retry harmless."""

    model_config = ConfigDict(extra="forbid")

    client_id: Annotated[str, Field(min_length=1, max_length=128)]
    kind: MessageKind
    body: dict[str, Any] = Field(default_factory=dict)
    reply_to: UUID | None = None
    forwarded_from: Annotated[str | None, Field(max_length=120)] = None
    attachments: Annotated[list[UploadSourceIn | FileSourceIn], Field(max_length=10)] = Field(
        default_factory=list
    )


class AttachmentLinkOut(BaseModel):
    """A short-lived link to an attachment's bytes."""

    url: str
    expires_at: datetime


def sources_of(items: list[UploadSourceIn | FileSourceIn]) -> tuple[AttachmentSource, ...]:
    """The uploads and File Manager files of one send."""
    return tuple(
        FromUpload(item.upload_id) if isinstance(item, UploadSourceIn) else FromFile(item.file_id)
        for item in items
    )


class MessageEditIn(BaseModel):
    """The new text of the author's own message."""

    model_config = ConfigDict(extra="forbid")

    text: Annotated[str, Field(min_length=1, max_length=10_000)]


class DeleteMessagesIn(BaseModel):
    """The messages to remove, and from whom."""

    model_config = ConfigDict(extra="forbid")

    ids: Annotated[list[UUID], Field(min_length=1, max_length=100)]
    for_everyone: bool = Field(
        default=True,
        description=(
            "Remove the account's own messages from both sides. The other side's messages, and "
            "every message when this is false, go only from this account's view."
        ),
    )


class ReactionIn(BaseModel):
    """The emoji to put on a message, or to take back."""

    model_config = ConfigDict(extra="forbid")

    emoji: Annotated[str, Field(min_length=1, max_length=32)]


def _actor(access: MessagingAccess) -> Actor:
    return Actor(access.account_id, access.user_id, access.kind)


def build_messages_router(
    messages: Messages,
    transactions: Transactions,
    ports: PortDirectory,
) -> APIRouter:
    """History, sends and batch deletion of a conversation's messages."""
    router = APIRouter(prefix="/v1/conversations/{conversation_id}/messages", tags=["messaging"])
    dependency = require_member(transactions, ports)

    @router.get("")
    async def history(
        access: Annotated[MessagingAccess, Depends(dependency)],
        conversation_id: UUID,
        after_seq: Annotated[int | None, Query(ge=0)] = None,
        before_seq: Annotated[int | None, Query(ge=0)] = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 50,
    ) -> MessagePageOut:
        """The conversation's history, oldest first, for a reconnect or a scroll back."""
        return page_out(
            await messages.history(
                _actor(access), conversation_id, MessagePage(after_seq, before_seq, limit)
            )
        )

    @router.post("", status_code=HTTPStatus.CREATED)
    async def send(
        access: Annotated[MessagingAccess, Depends(dependency)],
        conversation_id: UUID,
        body: MessageCreateIn,
    ) -> ConversationMessageOut:
        """Append a message; a blocked conversation refuses with 403."""
        return message_out(
            await messages.send(
                _actor(access),
                conversation_id,
                IncomingMessage(
                    body.client_id,
                    body.kind,
                    body.body,
                    body.reply_to,
                    body.forwarded_from,
                    sources_of(body.attachments),
                ),
            )
        )

    @router.post("/delete", status_code=HTTPStatus.NO_CONTENT)
    async def delete_many(
        access: Annotated[MessagingAccess, Depends(dependency)],
        conversation_id: UUID,
        body: DeleteMessagesIn,
    ) -> Response:
        """Remove messages from both sides or only from this account's view."""
        await messages.delete(
            _actor(access), conversation_id, body.ids, for_everyone=body.for_everyone
        )
        return Response(status_code=HTTPStatus.NO_CONTENT)

    @router.get("/pins")
    async def pins(
        access: Annotated[MessagingAccess, Depends(dependency)],
        conversation_id: UUID,
    ) -> list[ConversationMessageOut]:
        """The conversation's pinned messages, in the order they were pinned."""
        return [
            message_out(item) for item in await messages.pinned(_actor(access), conversation_id)
        ]

    return router


def build_message_actions_router(
    messages: Messages,
    conversations: Conversations,
    transactions: Transactions,
    ports: PortDirectory,
) -> APIRouter:
    """Edit, delete, react and pin one message."""
    router = APIRouter(
        prefix="/v1/conversations/{conversation_id}/messages/{message_id}",
        tags=["messaging"],
    )
    dependency = require_member(transactions, ports)

    @router.patch("")
    async def edit(
        access: Annotated[MessagingAccess, Depends(dependency)],
        conversation_id: UUID,
        message_id: UUID,
        body: MessageEditIn,
    ) -> ConversationMessageOut:
        """Change the author's own text within the hour."""
        return message_out(
            await messages.edit(_actor(access), conversation_id, message_id, body.text)
        )

    @router.delete("", status_code=HTTPStatus.NO_CONTENT)
    async def delete_one(
        access: Annotated[MessagingAccess, Depends(dependency)],
        conversation_id: UUID,
        message_id: UUID,
    ) -> Response:
        """Remove one message: the account's own from both sides, any other from its view."""
        await messages.delete(_actor(access), conversation_id, [message_id], single=True)
        return Response(status_code=HTTPStatus.NO_CONTENT)

    @router.post("/react")
    async def react(
        access: Annotated[MessagingAccess, Depends(dependency)],
        conversation_id: UUID,
        message_id: UUID,
        body: ReactionIn,
    ) -> ConversationMessageOut:
        """Put an emoji on a message, or take the same one back."""
        return message_out(
            await messages.react(_actor(access), conversation_id, message_id, body.emoji)
        )

    @router.post("/pin")
    async def pin(
        access: Annotated[MessagingAccess, Depends(dependency)],
        conversation_id: UUID,
        message_id: UUID,
    ) -> ConversationOut:
        """Pin the message at the end of the list, or unpin it when it already is."""
        await messages.pin(_actor(access), conversation_id, message_id)
        return conversation_out(await conversations.get(_actor(access), conversation_id))

    return router


def build_message_attachment_router(
    messages: Messages, transactions: Transactions, ports: PortDirectory
) -> APIRouter:
    """The signed download link of one attachment."""
    router = APIRouter(
        prefix="/v1/conversations/{conversation_id}/messages/{message_id}/attachments",
        tags=["messaging"],
    )
    dependency = require_member(transactions, ports)

    @router.get("/{attachment_id}/download")
    async def download(
        access: Annotated[MessagingAccess, Depends(dependency)],
        conversation_id: UUID,
        message_id: UUID,
        attachment_id: UUID,
    ) -> AttachmentLinkOut:
        """A 15-minute link to the attachment's bytes."""
        link = await messages.download(_actor(access), conversation_id, message_id, attachment_id)
        return AttachmentLinkOut(url=link.url, expires_at=link.expires_at)

    return router
