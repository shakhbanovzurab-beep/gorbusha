"""A person's conversation socket from `hello` to its end (G4.4, ADR 0099).

After the one-use ticket, identity names the person and workspaces names the account. The
socket listens to its account's Valkey topic, which carries every frame of every
conversation the account is in, including one it has never opened. `subscribe` is kept for
older clients and only acknowledges. `send` persists through the same application service
as REST, which publishes the message; `read`, `typing` and the call signals check the
conversation belongs to the account first. Presence is a Valkey key with a TTL, published to
the accounts it talks to when the first socket opens or the last one closes. REST is the
source of truth: a reconnecting client asks history for the messages after its last `seq`.
"""

import asyncio
import contextlib
import json
from dataclasses import dataclass
from http import HTTPStatus
from typing import Any
from uuid import UUID

import structlog
from redis.asyncio import Redis
from redis.asyncio.client import PubSub
from redis.exceptions import RedisError

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.web.sockets import (
    GatewaySocket,
    Hello,
    SocketClose,
    SocketRefusedError,
    close_code_for,
)
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.identity.contracts.sockets import socket_principal
from gorbusha.features.messaging.application.conversation_models import Actor, Parties
from gorbusha.features.messaging.application.conversations import Conversations
from gorbusha.features.messaging.application.message_sending import IncomingMessage
from gorbusha.features.messaging.application.messages import Messages
from gorbusha.features.messaging.application.presence import Presence
from gorbusha.features.messaging.application.realtime import MessageTopics, account_channel
from gorbusha.features.messaging.application.tickets import Tickets
from gorbusha.features.messaging.channels.ws_calls import CALL_FRAMES, CallRelay
from gorbusha.features.messaging.channels.ws_frames import (
    optional_text,
    optional_uuid,
    positive,
    send_error,
    sources,
    uuid_of,
)
from gorbusha.features.messaging.domain.messages import MessageKind
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, Permission, choose_account

ROUTE = "/v1/ws/messaging"
FRAME_MAX = 64 * 1024
IDLE_SECONDS = 75
# Стороны беседы не меняются; кэш на сокет экономит запрос на каждый кадр ICE и typing.
PARTIES_CACHED = 512
log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class SessionParts:
    """What a socket session reads and writes."""

    transactions: Transactions
    ports: PortDirectory
    conversations: Conversations
    messages: Messages
    presence: Presence
    topics: MessageTopics
    valkey: Redis
    tickets: Tickets


class MessagingSessions:
    """The socket sessions of the messaging gateway."""

    def __init__(self, parts: SessionParts) -> None:
        self._transactions = parts.transactions
        self._ports = parts.ports
        self._conversations = parts.conversations
        self._messages = parts.messages
        self._presence = parts.presence
        self._topics = parts.topics
        self._valkey = parts.valkey
        self._tickets = parts.tickets
        self._calls = CallRelay(parts.topics, parts.messages)

    async def serve(self, socket: GatewaySocket) -> None:
        """Run one conversation socket."""
        hello = await socket.hello()
        if hello.version != 1:
            raise SocketRefusedError(SocketClose.BAD_HELLO, "bad_hello")
        access = await self._tickets.consume(hello.token)
        if access is None:
            raise SocketRefusedError(SocketClose.UNAUTHORIZED, "ticket_invalid")
        principal = await socket_principal(self._ports, Hello(hello.version, access, hello.fields))
        actor = await self._actor(principal, hello.fields.get("account_id"))
        await socket.send_json(
            {
                "type": "hello",
                "user_id": str(actor.user_id),
                "account_id": str(actor.org_id),
            }
        )
        pubsub = self._valkey.pubsub(ignore_subscribe_messages=True)
        await pubsub.subscribe(account_channel(actor.org_id))
        listener = asyncio.create_task(self._listen(socket, pubsub))
        await self._presence.joined(actor.org_id, actor.user_id)
        # A peer that was already online from another tab is still online: say so again.
        counterparts = await self._conversations.counterparts(actor)
        await self._topics.presence(counterparts, actor.org_id, online=True)
        known: dict[UUID, Parties] = {}
        try:
            await self._frames(socket, actor, known)
        finally:
            listener.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await listener
            with contextlib.suppress(RedisError, OSError):
                await pubsub.aclose()  # type: ignore[no-untyped-call]
            if await self._presence.left(actor.org_id):
                await self._topics.presence(
                    await self._conversations.counterparts(actor), actor.org_id, online=False
                )

    async def _actor(self, principal: Principal, wanted: object) -> Actor:
        async with self._transactions.begin(
            TenancyScope(principal.user_id), read_only=True
        ) as session:
            memberships = list(
                await self._ports.get(ACCOUNT_READER).memberships(session, principal.user_id)
            )
        if wanted is not None:
            try:
                account_id = UUID(str(wanted))
            except ValueError as error:
                raise SocketRefusedError(SocketClose.FORBIDDEN, "account_not_found") from error
            memberships = [item for item in memberships if item.org_id == account_id]
        try:
            membership = choose_account(memberships, None, Permission.CABINET)
        except AppError as refused:
            raise SocketRefusedError(close_code_for(refused.status), refused.code) from refused
        return Actor(membership.org_id, principal.user_id, membership.kind)

    async def _frames(
        self, socket: GatewaySocket, actor: Actor, known: dict[UUID, Parties]
    ) -> None:
        iterator = socket.frames()
        while True:
            try:
                async with asyncio.timeout(IDLE_SECONDS):
                    frame = await anext(iterator)
            except TimeoutError:
                return
            except StopAsyncIteration:
                return
            if isinstance(frame, bytes):
                await send_error(socket, "bad_frame")
                continue
            if len(frame.encode()) > FRAME_MAX:
                await send_error(socket, "frame_too_large")
                continue
            await self._presence.touched(actor.org_id)
            try:
                await self._frame(socket, actor, known, frame)
            except AppError as refused:
                await send_error(socket, refused.code)
            except ValueError, KeyError, TypeError:
                await send_error(socket, "bad_frame")

    async def _frame(
        self, socket: GatewaySocket, actor: Actor, known: dict[UUID, Parties], text: str
    ) -> None:
        frame = json.loads(text)
        if not isinstance(frame, dict):
            raise ValueError("not an object")
        kind = frame.get("type")
        if kind == "ping":
            await socket.send_json({"type": "pong"})
        elif kind == "send":
            await self._send(actor, frame)
        elif kind == "read":
            conversation_id = uuid_of(frame.get("conversation_id"))
            await self._conversations.read(actor, conversation_id, positive(frame.get("seq")))
        elif kind in {"subscribe", "typing"} or kind in CALL_FRAMES:
            await self._conversation_frame(socket, actor, known, frame)
        else:
            await send_error(socket, "bad_frame")

    async def _conversation_frame(
        self,
        socket: GatewaySocket,
        actor: Actor,
        known: dict[UUID, Parties],
        frame: dict[str, Any],
    ) -> None:
        """A frame about one conversation of the account: checked before anything is relayed."""
        conversation_id = uuid_of(frame.get("conversation_id"))
        parties = await self._parties(actor, known, conversation_id)
        kind = frame["type"]
        if kind == "subscribe":
            await socket.send_json({"type": "subscribed", "conversation_id": str(conversation_id)})
            return
        if kind == "typing":
            await self._topics.typing(parties, conversation_id, actor.user_id, actor.org_id)
            return
        if kind == "call.invite":
            facts = await self._conversations.get(actor, conversation_id)
            if facts.counterpart.blocked:
                raise AppError("conversation_blocked", HTTPStatus.FORBIDDEN)
        await self._calls.relay(actor, parties, frame)

    async def _parties(
        self, actor: Actor, known: dict[UUID, Parties], conversation_id: UUID
    ) -> Parties:
        """The conversation's accounts; a foreign conversation is `conversation_not_found`."""
        found = known.get(conversation_id)
        if found is None:
            found = await self._conversations.parties(actor, conversation_id)
            if len(known) >= PARTIES_CACHED:
                known.clear()
            known[conversation_id] = found
        return found

    async def _send(self, actor: Actor, frame: dict[str, Any]) -> None:
        body = frame.get("body") or {}
        if not isinstance(body, dict):
            raise ValueError("body is not an object")
        await self._messages.send(
            actor,
            uuid_of(frame.get("conversation_id")),
            IncomingMessage(
                str(frame["client_id"]),
                MessageKind(str(frame["kind"])),
                body,
                optional_uuid(frame.get("reply_to")),
                optional_text(frame.get("forwarded_from")),
                sources(frame.get("attachments")),
            ),
        )

    async def _listen(self, socket: GatewaySocket, pubsub: PubSub) -> None:
        while True:
            try:
                item = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            except RuntimeError:
                # Подписка ещё не установлена: сессия подписывается сразу после hello.
                await asyncio.sleep(0.05)
                continue
            except RedisError, OSError, TimeoutError:
                return
            if not item or item.get("type") != "message":
                continue
            data = item.get("data")
            if isinstance(data, bytes):
                data = data.decode()
            if isinstance(data, str):
                await socket.send_json(json.loads(data))
