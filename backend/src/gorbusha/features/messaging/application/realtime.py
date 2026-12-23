"""Account topics on Valkey: the REST and socket paths publish; every socket listens (G4.4).

Each frame of a conversation goes to the topic of both its accounts, and a socket listens to
its own account's topic from `hello` on (ADR 0099). So a conversation the other side has
never opened, or has hidden, reaches it with its first message or call, and a socket needs
one subscription, not one per conversation. The database is the source of truth; a topic
only accelerates the live delivery. A publish that fails changes nothing: the next REST
history read returns the message anyway.
"""

import asyncio
import json
from collections.abc import Iterable, Sequence
from typing import Any
from uuid import UUID

import structlog
from redis.asyncio import Redis
from redis.exceptions import RedisError

from gorbusha.core.kv.channels import PUBLISH_SECONDS
from gorbusha.core.kv.keys import build_key
from gorbusha.features.messaging.application.conversation_models import Parties
from gorbusha.features.messaging.application.facts import MessageFacts

log = structlog.stdlib.get_logger(__name__)


def account_channel(org_id: UUID) -> str:
    """The topic of one account: the frames of every conversation it is in."""
    return build_key("messaging", "account", str(org_id))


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
            "delivered": facts.delivered,
            "revision": facts.revision,
            "reply_to": None if facts.reply_to is None else str(facts.reply_to),
            "forwarded_from": facts.forwarded_from,
            "edited_at": None if facts.edited_at is None else facts.edited_at.isoformat(),
            "reactions": facts.reactions,
            # Кадр один на обе стороны: свою реакцию клиент находит по себе в reacted_by.
            "my_reaction": facts.my_reaction,
            "reacted_by": facts.reacted_by,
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

    async def message(self, parties: Parties, conversation_id: UUID, facts: MessageFacts) -> None:
        await self._publish(parties.accounts, message_frame(conversation_id, facts))

    async def updated(
        self, readers: Iterable[UUID], conversation_id: UUID, facts: MessageFacts
    ) -> None:
        """An edit or a reaction on a message, for the accounts that still see it."""
        frame = message_frame(conversation_id, facts)
        await self._publish(readers, {**frame, "type": "message.updated"})

    async def deleted(
        self, accounts: Iterable[UUID], conversation_id: UUID, ids: Iterable[UUID], revision: int
    ) -> None:
        """These messages are gone for these accounts."""
        await self._publish(
            accounts,
            {
                "type": "message.deleted",
                "conversation_id": str(conversation_id),
                "ids": [str(item) for item in ids],
                "revision": revision,
            },
        )

    async def pinned(
        self, parties: Parties, conversation_id: UUID, message_ids: Sequence[UUID]
    ) -> None:
        """The conversation's pinned messages changed, in their order."""
        await self._publish(
            parties.accounts,
            {
                "type": "conversation.pinned",
                "conversation_id": str(conversation_id),
                "pinned_message_ids": [str(item) for item in message_ids],
                # Old clients read the first pin; new ones use the whole ordered list.
                "pinned_message_id": str(message_ids[0]) if message_ids else None,
            },
        )

    async def call(self, parties: Parties, frame: dict[str, Any]) -> None:
        """Relay one call-signalling frame; media never reaches the server."""
        await self._publish(parties.accounts, frame)

    async def read(
        self, parties: Parties, conversation_id: UUID, user_id: UUID, org_id: UUID, seq: int
    ) -> None:
        await self._publish(
            parties.accounts,
            {
                "type": "read",
                "conversation_id": str(conversation_id),
                "user_id": str(user_id),
                "account_id": str(org_id),
                "seq": seq,
            },
        )

    async def delivered(
        self, parties: Parties, conversation_id: UUID, org_id: UUID, seq: int
    ) -> None:
        """A device of this account received the conversation up to `seq`."""
        await self._publish(
            (parties.counterpart(org_id),),
            {
                "type": "delivered",
                "conversation_id": str(conversation_id),
                "account_id": str(org_id),
                "seq": seq,
            },
        )

    async def changed(self, accounts: Iterable[UUID], conversation_id: UUID) -> None:
        """The conversation's own state changed (pin, hide, block): read it again."""
        await self._publish(
            accounts, {"type": "conversation.changed", "conversation_id": str(conversation_id)}
        )

    async def typing(
        self, parties: Parties, conversation_id: UUID, user_id: UUID, org_id: UUID
    ) -> None:
        """Someone of this account is typing; only the other side's topic needs it."""
        await self._publish(
            (parties.counterpart(org_id),),
            {
                "type": "typing",
                "conversation_id": str(conversation_id),
                "user_id": str(user_id),
                "account_id": str(org_id),
            },
        )

    async def presence(self, counterparts: Iterable[UUID], org_id: UUID, *, online: bool) -> None:
        """This account came online or left; each account it talks to hears it once."""
        frame = {"type": "presence", "account_id": str(org_id), "online": online}
        await self._publish(set(counterparts), frame)

    async def _publish(self, accounts: Iterable[UUID], frame: dict[str, Any]) -> None:
        topics = [account_channel(org_id) for org_id in accounts]
        if not topics:
            return
        payload = json.dumps(frame, ensure_ascii=False)
        try:
            async with (
                asyncio.timeout(PUBLISH_SECONDS),
                self._valkey.pipeline(transaction=False) as pipeline,
            ):
                for topic in topics:
                    await pipeline.publish(topic, payload)
                await pipeline.execute()
        except RedisError, TimeoutError, OSError:
            log.warning("Кадр сокета не опубликован", frame_type=frame.get("type"))
