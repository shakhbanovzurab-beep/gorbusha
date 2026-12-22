"""The messaging routes' answer shapes (G4.2)."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel

from gorbusha.features.messaging.application.conversation_facts import ConversationFacts
from gorbusha.features.messaging.application.facts import (
    AttachmentFacts,
    MessageFacts,
    MessagePageFacts,
)


class CounterpartOut(BaseModel):
    """The other account, with this account's unread, pin and block state."""

    account_id: UUID
    name: str
    phone: str
    online: bool
    unread: int
    pinned: bool
    blocked: bool
    avatar_url: str | None


class LastMessageOut(BaseModel):
    seq: int
    kind: str
    text: str
    at: datetime
    from_me: bool


class ConversationOut(BaseModel):
    id: UUID
    kind: str
    counterpart: CounterpartOut
    last_message: LastMessageOut | None
    pinned_message_id: UUID | None
    pinned_message_ids: list[UUID]
    pinned: bool
    hidden: bool
    # Ревизия сообщений беседы и четыре квитанции: свои и собеседника (ADR 0112).
    revision: int
    read_seq: int
    delivered_seq: int
    peer_read_seq: int
    peer_delivered_seq: int


class ConversationAttachmentOut(BaseModel):
    id: UUID
    name: str
    content_type: str
    size_bytes: int
    image: bool
    url: str | None


class SenderOut(BaseModel):
    account_id: UUID
    user_id: UUID
    name: str


class ConversationMessageOut(BaseModel):
    id: UUID
    client_id: str
    seq: int
    from_me: bool
    sender: SenderOut
    at: datetime
    kind: str
    body: dict[str, Any]
    read: bool
    delivered: bool
    revision: int
    reply_to: UUID | None
    forwarded_from: str | None
    edited_at: datetime | None
    reactions: dict[str, int]
    my_reaction: str | None
    reacted_by: dict[str, str]
    attachments: list[ConversationAttachmentOut]


class MessagePageOut(BaseModel):
    items: list[ConversationMessageOut]
    next_cursor: str | None
    revision: int


def conversation_out(facts: ConversationFacts) -> ConversationOut:
    return ConversationOut(
        id=facts.id,
        kind=facts.kind,
        counterpart=CounterpartOut(
            account_id=facts.counterpart.account_id,
            name=facts.counterpart.name,
            phone=facts.counterpart.phone,
            online=facts.counterpart.online,
            unread=facts.counterpart.unread,
            pinned=facts.counterpart.pinned,
            blocked=facts.counterpart.blocked,
            avatar_url=facts.counterpart.avatar_url,
        ),
        last_message=(
            None
            if facts.last_message is None
            else LastMessageOut(
                seq=facts.last_message.seq,
                kind=facts.last_message.kind,
                text=facts.last_message.text,
                at=facts.last_message.at,
                from_me=facts.last_message.from_me,
            )
        ),
        pinned_message_id=facts.pinned_message_id,
        pinned_message_ids=list(facts.pinned_message_ids),
        pinned=facts.pinned,
        hidden=facts.hidden,
        revision=facts.revision,
        read_seq=facts.read_seq,
        delivered_seq=facts.delivered_seq,
        peer_read_seq=facts.peer.read,
        peer_delivered_seq=facts.peer.delivered,
    )


def attachment_out(facts: AttachmentFacts) -> ConversationAttachmentOut:
    return ConversationAttachmentOut(
        id=facts.id,
        name=facts.name,
        content_type=facts.content_type,
        size_bytes=facts.size_bytes,
        image=facts.image,
        url=facts.url,
    )


def message_out(facts: MessageFacts) -> ConversationMessageOut:
    return ConversationMessageOut(
        id=facts.id,
        client_id=facts.client_id,
        seq=facts.seq,
        from_me=facts.from_me,
        sender=SenderOut(
            account_id=facts.sender_org_id,
            user_id=facts.sender_user_id,
            name=facts.sender_name,
        ),
        at=facts.at,
        kind=facts.kind,
        body=facts.body,
        read=facts.read,
        delivered=facts.delivered,
        revision=facts.revision,
        reply_to=facts.reply_to,
        forwarded_from=facts.forwarded_from,
        edited_at=facts.edited_at,
        reactions=facts.reactions,
        my_reaction=facts.my_reaction,
        reacted_by=facts.reacted_by,
        attachments=[attachment_out(item) for item in facts.attachments],
    )


def page_out(facts: MessagePageFacts) -> MessagePageOut:
    return MessagePageOut(
        items=[message_out(item) for item in facts.items],
        next_cursor=facts.next_cursor,
        revision=facts.revision,
    )
