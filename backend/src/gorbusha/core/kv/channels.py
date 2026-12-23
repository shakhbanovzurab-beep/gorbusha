"""One multiplexed Valkey pub/sub connection per slice and process, with local fan-out.

A pub/sub connection is dedicated until it closes, so opening one per WebSocket or SSE
stream exhausts the bounded Valkey pool long before the process's socket capacity. The hub
keeps one connection for all local subscribers of its channels and hands each message to
every local queue; a channel is subscribed while it has listeners and dropped when the last
one leaves.

Pub/sub keeps nothing for later, so a listener must know when it may rely on the channel:
`listen` opens only after Valkey confirmed the subscription, and a client that reads its
state after that misses no change. A listener that can no longer promise it — the connection
broke, or events came faster than it read them — gets `ConnectionError`: its client connects
again and re-reads, where a silent gap would leave a stale screen.
"""

import asyncio
import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final, Self

from redis.asyncio import Redis
from redis.asyncio.client import PubSub

from gorbusha.core.kv.connection import REDIS_FAILURES

POLL_SECONDS: Final = 0.05
# Кадр только ускоряет показ: запрос, который его публикует, не ждёт молчащий Valkey дольше.
PUBLISH_SECONDS: Final = 0.25
OPERATION_TIMEOUT_SECONDS: Final = 2.0
QUEUE_LIMIT: Final = 256


class _Listener:
    """One subscriber's events in order.

    A class and not a generator: a reader that waits with a timeout cancels `anext`, and a
    cancelled generator is finished, while here the next wait simply goes on.
    """

    def __init__(self) -> None:
        self._events: asyncio.Queue[bytes | str | None] = asyncio.Queue(maxsize=QUEUE_LIMIT)
        self._lost = False

    def __aiter__(self) -> Self:
        return self

    async def __anext__(self) -> bytes | str:
        event = None if self._lost else await self._events.get()
        if event is None:
            raise ConnectionError("channel hub unavailable")
        return event

    def offer(self, event: bytes | str) -> None:
        """Queue one event; a listener that is a whole queue behind has lost its place."""
        if self._events.full():
            self.fail()
        elif not self._lost:
            self._events.put_nowait(event)

    def fail(self) -> None:
        """End the stream: the queued events are stale beside the ones that are missing."""
        self._lost = True
        while not self._events.empty():
            self._events.get_nowait()
        # Будит того, кто уже ждёт событие; следующие ожидания завершит признак потери.
        self._events.put_nowait(None)


class ChannelHub:
    """Local fan-out of Valkey channels over one pub/sub connection."""

    def __init__(self, valkey: Redis) -> None:
        self._valkey = valkey
        self._listeners: dict[str, set[_Listener]] = {}
        self._confirmed: dict[str, asyncio.Event] = {}
        self._task: asyncio.Task[None] | None = None

    @asynccontextmanager
    async def listen(self, channel: str) -> AsyncIterator[AsyncIterator[bytes | str]]:
        """Every message published to `channel` from now on, while the listener is open."""
        listener = _Listener()
        self._listeners.setdefault(channel, set()).add(listener)
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._run())
        try:
            await self._opened(channel, listener)
            yield listener
        finally:
            await self._leave(channel, listener)

    async def _opened(self, channel: str, listener: _Listener) -> None:
        """Wait for the subscription; without one the listener starts as already lost."""
        confirmed = self._confirmed.setdefault(channel, asyncio.Event())
        try:
            async with asyncio.timeout(OPERATION_TIMEOUT_SECONDS):
                await confirmed.wait()
        except TimeoutError:
            listener.fail()

    async def _leave(self, channel: str, listener: _Listener) -> None:
        listeners = self._listeners.get(channel, set())
        listeners.discard(listener)
        if not listeners:
            self._listeners.pop(channel, None)
        if not self._listeners and self._task is not None:
            task, self._task = self._task, None
            self._confirmed.clear()
            task.cancel()
            await asyncio.wait({task})

    async def _run(self) -> None:
        subscribed: set[str] = set()
        pubsub: PubSub | None = None
        try:
            pubsub = self._valkey.pubsub()
            while self._listeners:
                subscribed = await self._sync(pubsub, subscribed)
                message = await self._next(pubsub)
                if message is not None:
                    self._dispatch(message)
        except REDIS_FAILURES:
            # Пока старое соединение закрывается, новый слушатель уже открывает своё.
            self._task = None
            self._fail_all()
        finally:
            if pubsub is not None:
                with contextlib.suppress(*REDIS_FAILURES):
                    await pubsub.aclose()

    async def _sync(self, pubsub: PubSub, subscribed: set[str]) -> set[str]:
        desired = set(self._listeners)
        added = desired - subscribed
        removed = subscribed - desired
        if added:
            await asyncio.wait_for(pubsub.subscribe(*added), OPERATION_TIMEOUT_SECONDS)
        if removed:
            for channel in removed:
                self._confirmed.pop(channel, None)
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
        name = message.get("channel")
        if isinstance(name, bytes):
            name = name.decode()
        if not isinstance(name, str):
            return
        if message.get("type") == "subscribe":
            self._confirmed.setdefault(name, asyncio.Event()).set()
            return
        data = message.get("data")
        if message.get("type") == "message" and isinstance(data, bytes | str):
            for listener in tuple(self._listeners.get(name, ())):
                listener.offer(data)

    def _fail_all(self) -> None:
        for listeners in self._listeners.values():
            for listener in listeners:
                listener.fail()
        waiting, self._confirmed = self._confirmed, {}
        for confirmed in waiting.values():
            confirmed.set()
