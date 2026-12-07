"""A person's conversation socket from `hello` to its end (G4.4).

After the one-use ticket, identity names the person and workspaces names the account.
`subscribe` checks the conversation belongs to the account, then joins its Valkey topic;
`send` persists through the same application service as REST, which publishes the message;
`read` and `typing` publish their frames. Presence is a Valkey key with a TTL, published to
the account's conversations when the first socket opens or the last one closes. REST is the
source of truth: a reconnecting client asks history for the messages after its last `seq`.
"""

import asyncio
import contextlib
import json
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import structlog
from redis.asyncio import Redis
from redis.asyncio.client import PubSub
from redis.exceptions import RedisError

from gorbusha.core.db.transactions import HomeTransactions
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
from gorbusha.features.messaging.application.conversation_models import Actor
from gorbusha.features.messaging.application.conversations import Conversations
from gorbusha.features.messaging.application.messages import (
    FromFile,
    FromUpload,
    IncomingMessage,
    Messages,
)
from gorbusha.features.messaging.application.presence import Presence
from gorbusha.features.messaging.application.realtime import MessageTopics, channel
from gorbusha.features.messaging.application.tickets import Tickets
from gorbusha.features.messaging.domain.messages import MessageKind
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, Permission, choose_account

ROUTE = "/v1/ws/messaging"
FRAME_MAX = 64 * 1024
IDLE_SECONDS = 75
log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class SessionParts:
    """What a socket session reads and writes."""

    transactions: HomeTransactions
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
        listener = asyncio.create_task(self._listen(socket, pubsub))
        await self._presence.joined(actor.org_id, actor.user_id)
        # A peer that was already online from another tab is still online: say so again.
        await self._topics.presence(await self._conversations.ids(actor), actor.org_id, online=True)
        try:
            await self._frames(socket, actor, pubsub)
        finally:
            listener.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await listener
            with contextlib.suppress(RedisError, OSError):
                await pubsub.aclose()  # type: ignore[no-untyped-call]
            if await self._presence.left(actor.org_id):
                await self._topics.presence(
                    await self._conversations.ids(actor), actor.org_id, online=False
                )

    async def _actor(self, principal: Principal, wanted: object) -> Actor:
        async with self._transactions.begin(
            TenancyScope(principal.home, principal.user_id), read_only=True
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
        return Actor(
            principal.home,
            membership.org_id,
            principal.user_id,
            membership.kind,
        )

    async def _frames(self, socket: GatewaySocket, actor: Actor, pubsub: PubSub) -> None:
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
                await _error(socket, "bad_frame")
                continue
            if len(frame.encode()) > FRAME_MAX:
                await _error(socket, "frame_too_large")
                continue
            await self._presence.touched(actor.org_id)
            try:
                await self._frame(socket, actor, pubsub, frame)
            except AppError as refused:
                await _error(socket, refused.code)
            except ValueError, KeyError, TypeError:
                await _error(socket, "bad_frame")

    async def _frame(self, socket: GatewaySocket, actor: Actor, pubsub: PubSub, text: str) -> None:
        frame = json.loads(text)
        if not isinstance(frame, dict):
            raise ValueError("not an object")
        match frame.get("type"):
            case "ping":
                await socket.send_json({"type": "pong"})
            case "subscribe":
                await self._subscribe(socket, actor, pubsub, frame)
            case "send":
                await self._send(actor, frame)
            case "read":
                await self._conversations.read(
                    actor,
                    _uuid(frame.get("conversation_id")),
                    _positive(frame.get("seq")),
                )
            case "typing":
                await self._topics.typing(
                    _uuid(frame.get("conversation_id")),
                    actor.user_id,
                    actor.org_id,
                )
            case "call.invite" | "call.answer" | "call.ice" | "call.decline" | "call.end":
                await self._call(actor, frame)
            case _:
                await _error(socket, "bad_frame")

    async def _subscribe(
        self,
        socket: GatewaySocket,
        actor: Actor,
        pubsub: PubSub,
        frame: dict[str, Any],
    ) -> None:
        conversation_id = _uuid(frame.get("conversation_id"))
        try:
            await self._conversations.get(actor, conversation_id)
        except AppError as refused:
            await _error(socket, refused.code)
            return
        await pubsub.subscribe(channel(conversation_id))
        await socket.send_json({"type": "subscribed", "conversation_id": str(conversation_id)})

    async def _call(self, actor: Actor, frame: dict[str, Any]) -> None:
        """Check the conversation and relay a WebRTC signal to both of its sides."""
        conversation_id = _uuid(frame.get("conversation_id"))
        call_id = _uuid(frame.get("call_id"))
        await self._conversations.get(actor, conversation_id)
        relay: dict[str, Any] = {
            "type": str(frame["type"]),
            "conversation_id": str(conversation_id),
            "call_id": str(call_id),
            "from": str(actor.org_id),
        }
        media = frame.get("media")
        if media is not None:
            relay["media"] = "video" if media == "video" else "audio"
        sdp = frame.get("sdp")
        if isinstance(sdp, str):
            relay["sdp"] = sdp[:20_000]
        candidate = frame.get("candidate")
        if isinstance(candidate, dict):
            relay["candidate"] = candidate
        outcome = frame.get("outcome")
        if outcome in {"ended", "missed", "declined"}:
            relay["outcome"] = outcome
        duration = frame.get("duration")
        if isinstance(duration, int) and not isinstance(duration, bool):
            relay["duration"] = max(0, min(duration, 86_400))
        await self._topics.call(conversation_id, relay)
        if frame["type"] in {"call.decline", "call.end"}:
            await self._record_call(actor, conversation_id, call_id, relay)

    async def _record_call(
        self,
        actor: Actor,
        conversation_id: UUID,
        call_id: UUID,
        relay: dict[str, Any],
    ) -> None:
        """Leave one service message in the thread; signalling still succeeds if it cannot."""
        outcome = (
            "declined" if relay["type"] == "call.decline" else str(relay.get("outcome", "ended"))
        )
        if outcome not in {"ended", "missed", "declined"}:
            outcome = "ended"
        media = "video" if relay.get("media") == "video" else "audio"
        duration = int(relay.get("duration", 0))
        try:
            await self._messages.send(
                actor,
                conversation_id,
                IncomingMessage(
                    f"call-{call_id}-{outcome}",
                    MessageKind.CALL,
                    {"media": media, "status": outcome, "duration": duration},
                    None,
                    None,
                    (),
                ),
            )
        except AppError:
            return

    async def _send(self, actor: Actor, frame: dict[str, Any]) -> None:
        body = frame.get("body") or {}
        if not isinstance(body, dict):
            raise ValueError("body is not an object")
        await self._messages.send(
            actor,
            _uuid(frame.get("conversation_id")),
            IncomingMessage(
                str(frame["client_id"]),
                MessageKind(str(frame["kind"])),
                body,
                _optional_uuid(frame.get("reply_to")),
                _optional_text(frame.get("forwarded_from")),
                _sources(frame.get("attachments")),
            ),
        )

    async def _listen(self, socket: GatewaySocket, pubsub: PubSub) -> None:
        while True:
            try:
                item = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            except RuntimeError:
                # No subscription yet: the session subscribes on its first frame.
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


def _uuid(value: object) -> UUID:
    return UUID(str(value))


def _optional_uuid(value: object) -> UUID | None:
    return None if value is None else _uuid(value)


def _optional_text(value: object) -> str | None:
    return None if value is None else str(value)[:120]


def _positive(value: object) -> int:
    number = int(str(value))
    if number < 0:
        raise ValueError("negative")
    return number


def _sources(value: object) -> tuple[FromUpload | FromFile, ...]:
    if value in (None, []):
        return ()
    if not isinstance(value, list):
        raise ValueError("attachments is not a list")
    sources: list[FromUpload | FromFile] = []
    for item in value:
        if not isinstance(item, dict):
            raise ValueError("attachment is not an object")
        if item.get("upload_id"):
            sources.append(FromUpload(_uuid(item["upload_id"])))
        elif item.get("file_id"):
            sources.append(FromFile(_uuid(item["file_id"])))
        else:
            raise ValueError("attachment has no source")
    return tuple(sources)


async def _error(socket: GatewaySocket, code: str) -> None:
    await socket.send_json({"type": "error", "code": code})
