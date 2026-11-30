"""Conversation topics on Valkey: the REST and socket paths publish; every socket listens (G4.4).

The database is the source of truth; a topic only accelerates the live delivery. A publish
that fails is logged nowhere and changes nothing: the next REST history read returns the
message anyway.
"""

import json
from collections.abc import Iterable, Sequence
from typing import Any
from uuid import UUID

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

from gorbusha.core.kv.keys import build_key
from gorbusha.features.messaging.application.facts import MessageFacts

log = structlog.stdlib.get_logger(__name__)


def channel(conversation_id: UUID) -> str:
    """The topic of one conversation."""
    return build_key("messaging", "conv", str(conversation_id))


def message_frame(conversation_id: UUID, facts: MessageFacts) -> dict[str, Any]:
    """A message as the socket sends it; the client compares the sender with its account."""
    return {
        "type": "message",
        "conversation_id": str(conversation_id),
        "message": {
            "id": str(facts.id),
            "client_id": facts.client_id,
            "seq": facts.seq,
            "sender": {
                "account_id": str(facts.sender_org_id),
                "user_id": str(facts.sender_user_id),
                "name": facts.sender_name,
            },
            "at": facts.at.isoformat(),
            "kind": facts.kind,
            "body": facts.body,
            "read": facts.read,
            "reply_to": None if facts.reply_to is None else str(facts.reply_to),
            "forwarded_from": facts.forwarded_from,
            "edited_at": None if facts.edited_at is None else facts.edited_at.isoformat(),
            "reactions": facts.reactions,
            "my_reaction": facts.my_reaction,
            "attachments": [
                {
                    "id": str(item.id),
                    "name": item.name,
                    "content_type": item.content_type,
                    "size_bytes": item.size_bytes,
                    "image": item.image,
                    "url": item.url,
                }
                for item in facts.attachments
            ],
        },
    }


class MessageTopics:
    """Publishes the frames of conversation and presence changes."""

    def __init__(self, valkey: Redis) -> None:
        self._valkey = valkey

    async def message(self, conversation_id: UUID, facts: MessageFacts) -> None:
        await self._publish(channel(conversation_id), message_frame(conversation_id, facts))

    async def updated(self, conversation_id: UUID, facts: MessageFacts) -> None:
        """An edit or a reaction on an existing message."""
        frame = message_frame(conversation_id, facts)
        await self._publish(channel(conversation_id), {**frame, "type": "message.updated"})

    async def deleted(self, conversation_id: UUID, ids: Iterable[UUID]) -> None:
        """The author hid some messages."""
        await self._publish(
            channel(conversation_id),
            {
                "type": "message.deleted",
                "conversation_id": str(conversation_id),
                "ids": [str(item) for item in ids],
            },
        )

    async def pinned(self, conversation_id: UUID, message_ids: Sequence[UUID]) -> None:
        """The conversation's pinned messages changed, in their order."""
        await self._publish(
            channel(conversation_id),
            {
                "type": "conversation.pinned",
                "conversation_id": str(conversation_id),
                "pinned_message_ids": [str(item) for item in message_ids],
                # Old clients read the first pin; new ones use the whole ordered list.
                "pinned_message_id": str(message_ids[0]) if message_ids else None,
            },
        )

    async def call(self, conversation_id: UUID, frame: dict[str, Any]) -> None:
        """Relay one call-signalling frame; media never reaches the server."""
        await self._publish(channel(conversation_id), frame)

    async def read(self, conversation_id: UUID, user_id: UUID, org_id: UUID, seq: int) -> None:
        await self._publish(
            channel(conversation_id),
            {
                "type": "read",
                "conversation_id": str(conversation_id),
                "user_id": str(user_id),
                "account_id": str(org_id),
                "seq": seq,
            },
        )

    async def typing(self, conversation_id: UUID, user_id: UUID, org_id: UUID) -> None:
        await self._publish(
            channel(conversation_id),
            {
                "type": "typing",
                "conversation_id": str(conversation_id),
                "user_id": str(user_id),
                "account_id": str(org_id),
            },
        )

    async def presence(
        self, conversation_ids: Iterable[UUID], org_id: UUID, *, online: bool
    ) -> None:
        frame = {
            "type": "presence",
            "account_id": str(org_id),
            "online": online,
        }
        for conversation_id in conversation_ids:
            await self._publish(channel(conversation_id), frame)

    async def _publish(self, topic: str, frame: dict[str, Any]) -> None:
        try:
            await self._valkey.publish(topic, json.dumps(frame, ensure_ascii=False))
        except RedisError, TimeoutError, OSError:
            log.warning("Кадр сокета не опубликован", topic=topic)
