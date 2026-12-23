"""Which Valkey is the primary now, as the sentinels say (ADR 0126).

Three sentinels watch the primary and its replica and promote the replica when two of them
agree that the primary is gone. They close the clients of a demoted primary, and a connection
that still meets a read-only server closes itself. Both ways the next call opens a new
connection, asks again and reaches the new primary, so a failover needs no restart and no
change of settings.

A primary that froze and woke up is worse than a dead one: its connections still work, and
until the sentinels demote it, about ten seconds later, it accepts writes that are then
erased. So a process in use also asks twice a second, and leaves the old primary at once.
Every failover raises the epoch of the sentinels' settings: an answer older than one already
heard comes from a sentinel that has not learned of the failover yet.

All sentinels are asked at once and the first that knows a healthy primary answers. Asked in
turn, one dead sentinel would cost its whole timeout, more than the 50 ms a call may wait
(§4.3), and a process whose calls are all that short would never connect.
"""

import asyncio
import contextlib
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import Final, NamedTuple
from urllib.parse import unquote, urlsplit

from pydantic import SecretStr
from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.asyncio.sentinel import MasterNotFoundError
from redis.backoff import NoBackoff
from redis.exceptions import RedisError

# Имя группы «основной и реплика» у часовых (deploy/staging/valkey/start-sentinel.sh).
PRIMARY_NAME: Final = "gorbusha"
SENTINEL_PORT: Final = 26379
# Часовые стоят в той же частной сети: живой отвечает за миллисекунды.
SENTINEL_TIMEOUT_SECONDS: Final = 1
# Столько процесс может писать в основной, которого часовые уже заменили.
CHECK_EVERY_SECONDS: Final = 0.5

type Address = tuple[str, int]


class Named(NamedTuple):
    """A sentinel's answer: the epoch of its settings and the primary they name."""

    epoch: int
    address: Address


class PrimaryLocator:
    """Answers a connection's question of where to connect; stands in for its pool."""

    # Поля, которые соединение redis-py читает у своего пула.
    is_master: Final = True
    check_connection: Final = False

    def __init__(
        self,
        urls: Sequence[SecretStr],
        client_name: str,
        moved: Callable[[], Awaitable[None]],
    ) -> None:
        self._sentinels = tuple(_sentinel_client(url, client_name) for url in urls)
        self._moved = moved
        self._known: Named | None = None
        self._check_at = 0.0
        self._checking: asyncio.Task[None] | None = None

    async def get_master_address(self) -> Address:
        """The primary's address; `MasterNotFoundError` when no sentinel knows a healthy one."""
        named = await self._ask()
        await self._learn(named)
        return named.address

    def check_soon(self) -> None:
        """Ask in the background whether the primary is still the same, twice a second at most."""
        now = time.monotonic()
        if self._known is None or now < self._check_at or self._checking is not None:
            return
        self._check_at = now + CHECK_EVERY_SECONDS
        self._checking = asyncio.create_task(self._check(), name="valkey-primary-check")

    def left(self, address: Address) -> bool:
        """Whether the address belongs to a server that is no longer the primary."""
        return self._known is not None and address != self._known.address

    async def answering(self) -> int:
        """How many sentinels answer and know a healthy primary; two are needed to fail over."""
        answers = await asyncio.gather(*(_primary_of(client) for client in self._sentinels))
        return sum(named is not None for named in answers)

    async def aclose(self) -> None:
        """Close the connections to the sentinels."""
        if self._checking is not None:
            self._checking.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._checking
        for client in self._sentinels:
            await client.aclose()

    async def _check(self) -> None:
        try:
            answers = await asyncio.gather(*(_primary_of(client) for client in self._sentinels))
            newest = max((named for named in answers if named is not None), default=None)
            if newest is not None and self._known is not None and newest.epoch > self._known.epoch:
                await self._learn(newest)
        finally:
            self._checking = None

    async def _learn(self, named: Named) -> None:
        moved = self._known is not None and named.address != self._known.address
        self._known = named
        if moved:
            # Свободные соединения пула ведут к прежнему основному: они больше не нужны.
            await self._moved()

    async def _ask(self) -> Named:
        # Ответ старше известного годится, только если новее ни у кого нет: часовых подняли заново.
        outdated: Named | None = None
        questions = [asyncio.ensure_future(_primary_of(client)) for client in self._sentinels]
        try:
            for answered in asyncio.as_completed(questions):
                named = await answered
                if named is None:
                    continue
                if self._known is None or named.epoch >= self._known.epoch:
                    return named
                outdated = named if outdated is None else max(outdated, named)
        finally:
            for question in questions:
                question.cancel()
            await asyncio.gather(*questions, return_exceptions=True)
        if outdated is not None:
            return outdated
        message = "часовые не назвали исправный основной Valkey"
        raise MasterNotFoundError(message)


async def _primary_of(client: Redis) -> Named | None:
    """The healthy primary this sentinel knows, or None: silent, or it holds the primary down."""
    try:
        state = await client.sentinel_master(PRIMARY_NAME)
    except RedisError, OSError, TimeoutError:
        return None
    # Тип ответа у клиента шире: без разбора ответ был бы логическим значением.
    if not isinstance(state, Mapping):
        return None
    if not state["is_master"] or state["is_sdown"] or state["is_odown"]:
        return None
    return Named(int(str(state["config-epoch"])), (str(state["ip"]), int(str(state["port"]))))


def _sentinel_client(url: SecretStr, client_name: str) -> Redis:
    parts = urlsplit(url.get_secret_value())
    return Redis(
        host=parts.hostname or "",
        port=parts.port or SENTINEL_PORT,
        username=unquote(parts.username) if parts.username else None,
        password=unquote(parts.password) if parts.password else None,
        ssl=parts.scheme == "rediss",
        socket_connect_timeout=SENTINEL_TIMEOUT_SECONDS,
        socket_timeout=SENTINEL_TIMEOUT_SECONDS,
        retry=Retry(NoBackoff(), 0),
        client_name=client_name,
    )
