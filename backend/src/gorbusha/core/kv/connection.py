"""Clients of the Redis-protocol servers of a process: Valkey and the LRU cache (§4.2).

One client with one bounded connection pool per server per process. Every call waits at
most its own deadline (`asyncio.timeout` at the call site), so the client never retries
by itself: a retried `SET NX` or rate-limit script could apply twice, and the caller
decides what a failure means — fail open, fail closed or a cache miss. redis-py drops a
connection whose reply was interrupted by a deadline, so no half-read reply returns to the
pool. A connection idle longer than the health-check interval is pinged before use: a
managed server closes idle connections, and the first call after a quiet spell would
otherwise fail on a dead socket (draft lesson).

Valkey may run as a primary with a replica. Then every new connection asks the sentinels for
the primary (`primary.py`), over the same bounded pool and with the same limits, and a
connection to a server that is no longer the primary closes when its call ends.
"""

from collections.abc import Sequence
from functools import partial
from typing import Final, override

from opentelemetry.instrumentation.redis import RedisInstrumentor
from opentelemetry.sdk.trace import TracerProvider
from pydantic import SecretStr
from redis.asyncio import BlockingConnectionPool, Connection, Redis, SSLConnection
from redis.asyncio.connection import AbstractConnection
from redis.asyncio.retry import Retry
from redis.asyncio.sentinel import SentinelManagedConnection, SentinelManagedSSLConnection
from redis.backoff import NoBackoff
from redis.exceptions import RedisError

from gorbusha.core.config.sections import SharedServicesSettings
from gorbusha.core.kv.primary import PrimaryLocator

# Предел запросов в работе у процесса API (§4.3): каждому хватает соединения без ожидания.
# Соединения открываются по требованию, поэтому запас ничего не стоит, пока не нужен.
MAX_CONNECTIONS: Final = 64
# Ожидание свободного соединения у вызова без своего дедлайна; вызов с дедлайном
# прерывается раньше.
POOL_WAIT_SECONDS: Final = 2
# Серверы стоят в той же частной сети. Адрес упавшего не отвечает вовсе, и столько ждал бы человек,
# чей вызов своего срока не задал.
CONNECT_TIMEOUT_SECONDS: Final = 0.5
# Страховка для вызовов без дедлайна; блокирующие чтения потоков задач короче (≤ 2 с).
SOCKET_TIMEOUT_SECONDS: Final = 5
HEALTH_CHECK_INTERVAL_SECONDS: Final = 30
# Сбой связи, дедлайн вызова и отказ сервера (например, OOM при noeviction) значат одно:
# сервер не ответил вовремя. Что из этого следует, решает вызывающий.
REDIS_FAILURES: Final = (RedisError, TimeoutError, OSError)


class PrimaryPool(BlockingConnectionPool):
    """A bounded pool whose connections go to the primary the sentinels name."""

    locator: PrimaryLocator | None = None

    @override
    async def get_connection(
        self, command_name: str | None = None, *keys: object, **options: object
    ) -> AbstractConnection:
        """A connection to the primary; a pool in use keeps checking who that is."""
        if self.locator is not None:
            self.locator.check_soon()
        # redis-py не описал типы этого метода.
        connection: AbstractConnection = await super().get_connection()  # type: ignore[no-untyped-call]
        return connection

    @override
    async def release(self, connection: AbstractConnection) -> None:
        """Take the connection back; one that leads to a former primary closes first."""
        if (
            self.locator is not None
            and isinstance(connection, Connection)
            and self.locator.left((connection.host, int(connection.port)))
        ):
            await connection.disconnect()
        await super().release(connection)

    @override
    async def aclose(self) -> None:
        """Close the pool's connections and the locator's."""
        await super().aclose()
        if self.locator is not None:
            await self.locator.aclose()


def connect_valkey(
    services: SharedServicesSettings,
    client_name: str,
    tracer_provider: TracerProvider | None = None,
) -> Redis:
    """The client of the process's Valkey, following the primary when sentinels are set."""
    return connect_redis(
        services.valkey_url,
        client_name,
        tracer_provider,
        sentinels=services.valkey_sentinel_urls,
    )


def connect_redis(
    url: SecretStr,
    client_name: str,
    tracer_provider: TracerProvider | None = None,
    *,
    sentinels: Sequence[SecretStr] = (),
) -> Redis:
    """A client over a bounded pool; connections open on first use, not here.

    `client_name` shows the process role in `CLIENT LIST` of the server. With a tracer
    provider every command becomes a client span with its arguments replaced by `?`. With
    `sentinels` the host and port of `url` are not used: the sentinels name the primary.
    """
    pool = PrimaryPool.from_url(
        url.get_secret_value(),
        max_connections=MAX_CONNECTIONS,
        timeout=POOL_WAIT_SECONDS,
        socket_connect_timeout=CONNECT_TIMEOUT_SECONDS,
        socket_timeout=SOCKET_TIMEOUT_SECONDS,
        socket_keepalive=True,
        health_check_interval=HEALTH_CHECK_INTERVAL_SECONDS,
        retry=Retry(NoBackoff(), 0),
        client_name=client_name,
    )
    if sentinels:
        moved = partial(pool.disconnect, inuse_connections=False)
        _follow_primary(pool, PrimaryLocator(sentinels, client_name, moved))
    client = Redis.from_pool(pool)
    if tracer_provider is not None:
        RedisInstrumentor.instrument_client(client, tracer_provider=tracer_provider)
    return client


def sentinels_of(client: Redis) -> PrimaryLocator | None:
    """The sentinels a client asks for its primary; None when it has a fixed address."""
    pool = client.connection_pool
    return pool.locator if isinstance(pool, PrimaryPool) else None


def _follow_primary(pool: PrimaryPool, locator: PrimaryLocator) -> None:
    """Make every connection the pool opens from now on ask the locator for its address."""
    over_tls = issubclass(pool.connection_class, SSLConnection)
    pool.locator = locator
    pool.connection_class = SentinelManagedSSLConnection if over_tls else SentinelManagedConnection
    pool.connection_kwargs["connection_pool"] = locator
