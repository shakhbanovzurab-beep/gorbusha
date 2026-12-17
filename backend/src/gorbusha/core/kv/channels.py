"""One multiplexed Valkey pub/sub connection per slice and process, with local fan-out.

A pub/sub connection is dedicated until it closes, so opening one per WebSocket or SSE
stream exhausts the bounded Valkey pool long before the process's socket capacity. The hub
keeps one connection for all local subscribers of its channels and hands each message to
every local queue; a channel is subscribed while it has listeners and dropped when the last
one leaves.
"""

import asyncio
import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from redis.asyncio import Redis
from redis.asyncio.client import PubSub
from redis.exceptions import RedisError

from gorbusha.core.kv.connection import REDIS_FAILURES

POLL_SECONDS: Final = 0.05
OPERATION_TIMEOUT_SECONDS: Final = 2.0
QUEUE_LIMIT: Final = 256
_FAILED: Final = object()


class ChannelHub:
    """Local fan-out of Valkey channels over one pub/sub connection."""

    def __init__(self, valkey: Redis) -> None:
        self._valkey = valkey
        self._subscribers: dict[str, set[asyncio.Queue[object]]] = {}
        self._task: asyncio.Task[None] | None = None

    @asynccontextmanager
    async def listen(self, channel: str) -> AsyncIterator[AsyncIterator[bytes | str]]:
        """Messages published to `channel` while the listener is open."""
        queue: asyncio.Queue[object] = asyncio.Queue(maxsize=QUEUE_LIMIT)
        self._subscribers.setdefault(channel, set()).add(queue)
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run())
        try:
            yield _events(queue)
        finally:
            subscribers = self._subscribers.get(channel)
            if subscribers is not None:
                subscribers.discard(queue)
                if not subscribers:
                    self._subscribers.pop(channel, None)
            if not self._subscribers and self._task is not None:
                task, self._task = self._task, None
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError, RedisError, OSError):
                    await task

    async def _run(self) -> None:
        try:
            pubsub = self._valkey.pubsub(ignore_subscribe_messages=True)
        except REDIS_FAILURES:
            self._fail_all()
            return
        subscribed: set[str] = set()
        try:
            while self._subscribers:
                subscribed = await self._sync(pubsub, subscribed)
                message = await self._next(pubsub)
                if message is not None:
                    self._dispatch(message)
        except asyncio.CancelledError:
            raise
        except RedisError, OSError, TimeoutError:
            self._fail_all()
        finally:
            with contextlib.suppress(RedisError, OSError, TimeoutError):
                await pubsub.aclose()  # type: ignore[no-untyped-call]

    async def _sync(self, pubsub: PubSub, subscribed: set[str]) -> set[str]:
        desired = set(self._subscribers)
        added = desired - subscribed
        removed = subscribed - desired
        if added:
            await asyncio.wait_for(pubsub.subscribe(*added), OPERATION_TIMEOUT_SECONDS)
        if removed:
            await asyncio.wait_for(pubsub.unsubscribe(*removed), OPERATION_TIMEOUT_SECONDS)
        return desired

    @staticmethod
    async def _next(pubsub: PubSub) -> dict[str, object] | None:
        try:
            message = await asyncio.wait_for(
                pubsub.get_message(timeout=POLL_SECONDS), OPERATION_TIMEOUT_SECONDS
            )
        except TimeoutError:
            return None
        return message if isinstance(message, dict) else None

    def _dispatch(self, message: dict[str, object]) -> None:
        if message.get("type") != "message":
            return
        name = message.get("channel")
        if isinstance(name, bytes):
            name = name.decode()
        data = message.get("data")
        if isinstance(name, str) and isinstance(data, bytes | str):
            for queue in tuple(self._subscribers.get(name, ())):
                _offer(queue, data)

    def _fail_all(self) -> None:
        for queues in tuple(self._subscribers.values()):
            for queue in tuple(queues):
                _offer(queue, _FAILED)


async def _events(queue: asyncio.Queue[object]) -> AsyncIterator[bytes | str]:
    while True:
        item = await queue.get()
        if item is _FAILED:
            raise ConnectionError("channel hub unavailable")
        if isinstance(item, bytes | str):
            yield item


def _offer(queue: asyncio.Queue[object], item: object) -> None:
    """Put one event, dropping the oldest when a slow listener is full."""
    if queue.full():
        with contextlib.suppress(asyncio.QueueEmpty):
            queue.get_nowait()
    with contextlib.suppress(asyncio.QueueFull):
        queue.put_nowait(item)
