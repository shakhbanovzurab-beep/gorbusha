"""The whiteboard live socket: patches, cursors and presence over Valkey (G8.13)."""

import asyncio
import contextlib
import json
import secrets
from collections.abc import Awaitable, Callable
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
    SocketClose,
    SocketRefusedError,
)
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER, Principal
from gorbusha.features.identity.contracts.sockets import socket_principal
from gorbusha.features.whiteboards.application.boards import Access, Whiteboards
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountStatus

ROUTE = "/v1/whiteboards/{board_id}/live"
FRAME_MAX = 2 * 1024 * 1024
ELEMENTS_MAX = 20_000
PRESENCE_TTL = 600
log = structlog.stdlib.get_logger(__name__)


def topic(board_id: UUID) -> str:
    return f"whiteboards:live:{board_id}"


def presence_key(board_id: UUID) -> str:
    return f"whiteboards:presence:{board_id}"


@dataclass(frozen=True, slots=True)
class SessionParts:
    transactions: HomeTransactions
    ports: PortDirectory
    boards: Whiteboards
    valkey: Redis


class WhiteboardSessions:
    """One live socket of a board."""

    def __init__(self, parts: SessionParts) -> None:
        self._transactions = parts.transactions
        self._ports = parts.ports
        self._boards = parts.boards
        self._valkey = parts.valkey

    async def serve(self, socket: GatewaySocket, board_id: UUID) -> None:
        hello = await socket.hello()
        if hello.version != 1:
            raise SocketRefusedError(SocketClose.BAD_HELLO, "bad_hello")
        principal = await socket_principal(self._ports, hello)
        account = await self._account(principal, hello.fields.get("account_id"))
        access = Access(principal.home, principal.user_id, account)
        if not await self._boards.can_view(access, board_id):
            raise SocketRefusedError(SocketClose.FORBIDDEN, "whiteboard_not_found")
        name = await self._name(principal)
        connection = secrets.token_hex(8)
        await self._joined(board_id, connection, principal.user_id, name)
        await socket.send_json({"type": "hello", "user_id": str(principal.user_id), "name": name})
        pubsub = self._valkey.pubsub(ignore_subscribe_messages=True)
        await pubsub.subscribe(topic(board_id))
        listener = asyncio.create_task(self._listen(socket, pubsub))
        await self._presence(board_id)
        try:
            await self._frames(socket, board_id, principal.user_id)
        finally:
            listener.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await listener
            with contextlib.suppress(RedisError, OSError):
                await pubsub.aclose()  # type: ignore[no-untyped-call]
            await self._left(board_id, connection, principal.user_id)
            await self._presence(board_id)

    async def _frames(self, socket: GatewaySocket, board_id: UUID, user_id: UUID) -> None:
        iterator = socket.frames()
        while True:
            try:
                async with asyncio.timeout(120):
                    frame = await anext(iterator)
            except TimeoutError:
                await socket.close(SocketClose.TRY_LATER, "idle")
                return
            except StopAsyncIteration:
                return
            if not isinstance(frame, str) or len(frame) > FRAME_MAX:
                continue
            data = _accepted(frame)
            if data is None:
                continue
            data["from"] = str(user_id)
            with contextlib.suppress(RedisError, OSError):
                await self._valkey.publish(topic(board_id), json.dumps(data, ensure_ascii=False))
                await self._valkey.expire(presence_key(board_id), PRESENCE_TTL)

    async def _listen(self, socket: GatewaySocket, pubsub: PubSub) -> None:
        while True:
            try:
                item = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            except RedisError, OSError:
                return
            if item is None:
                continue
            payload = item.get("data")
            if isinstance(payload, bytes):
                with contextlib.suppress(Exception):
                    await socket.send_json(json.loads(payload))
            await asyncio.sleep(0)

    def handler(self, board_id: UUID) -> Callable[[GatewaySocket], Awaitable[None]]:
        """The gateway's session for one board path."""

        async def serve(socket: GatewaySocket) -> None:
            await self.serve(socket, board_id)

        return serve

    async def _account(self, principal: Principal, raw: object) -> UUID | None:
        if raw is None:
            return None
        try:
            wanted = UUID(str(raw))
        except ValueError as error:
            raise SocketRefusedError(SocketClose.FORBIDDEN, "account_not_found") from error
        async with self._transactions.begin(
            TenancyScope(principal.home, principal.user_id), read_only=True
        ) as session:
            memberships = await self._ports.get(ACCOUNT_READER).memberships(
                session, principal.user_id
            )
        for membership in memberships:
            if membership.org_id == wanted and membership.status is AccountStatus.ACTIVE:
                return wanted
        raise SocketRefusedError(SocketClose.FORBIDDEN, "account_not_found")

    async def _name(self, principal: Principal) -> str:
        readers = self._ports.all(ACCOUNT_PROFILE_READER)
        if not readers:
            return "Участник"
        try:
            async with self._transactions.begin(
                TenancyScope(principal.home, principal.user_id), read_only=True
            ) as session:
                found = await readers[0].profile(session, principal.user_id)
            return "Участник" if found is None else found.display_name
        except AppError, LookupError:
            return "Участник"

    async def _joined(self, board_id: UUID, connection: str, user_id: UUID, name: str) -> None:
        with contextlib.suppress(RedisError, OSError):
            await self._valkey.hset(presence_key(board_id), connection, f"{user_id}|{name}")
            await self._valkey.expire(presence_key(board_id), PRESENCE_TTL)
            await self._valkey.publish(
                topic(board_id),
                json.dumps(
                    {"type": "joined", "user_id": str(user_id), "name": name},
                    ensure_ascii=False,
                ),
            )
        await self._presence(board_id)

    async def _left(self, board_id: UUID, connection: str, user_id: UUID) -> None:
        with contextlib.suppress(RedisError, OSError):
            await self._valkey.hdel(presence_key(board_id), connection)
            await self._valkey.publish(
                topic(board_id),
                json.dumps({"type": "left", "user_id": str(user_id)}),
            )

    async def _presence(self, board_id: UUID) -> None:
        try:
            rows = await self._valkey.hvals(presence_key(board_id))
        except RedisError, OSError:
            return
        people = []
        for raw in rows:
            value = raw.decode() if isinstance(raw, bytes) else str(raw)
            user_id, _, name = value.partition("|")
            people.append({"user_id": user_id, "name": name})
        with contextlib.suppress(RedisError, OSError):
            await self._valkey.publish(
                topic(board_id),
                json.dumps({"type": "presence", "people": people}, ensure_ascii=False),
            )


def _accepted(frame: str) -> dict[str, Any] | None:
    try:
        data = json.loads(frame)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    kind = data.get("type")
    valid = kind in {"patch", "scene", "cursor", "saved"}
    if kind in {"patch", "scene"}:
        valid = valid and _valid_patch(data)
    elif kind == "cursor":
        valid = valid and _numbers(data.get("x"), data.get("y"))
    elif kind == "saved":
        valid = valid and isinstance(data.get("version"), int)
    return data if valid else None


def _valid_patch(data: dict[str, Any]) -> bool:
    elements = data.get("elements")
    files = data.get("files", {})
    if not isinstance(elements, list) or len(elements) > ELEMENTS_MAX:
        return False
    return isinstance(files, (list, dict))


def _numbers(*values: object) -> bool:
    return all(isinstance(item, (int, float)) for item in values)
