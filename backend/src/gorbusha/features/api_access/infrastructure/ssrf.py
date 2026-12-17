"""The webhook SSRF guard: HTTPS, a public DNS answer and no credentials (G5.5).

Validation and the actual connection share one resolver: the guarded transport resolves
the host again, refuses every non-public answer and connects to the validated address while
TLS still verifies the original hostname, so a DNS rebinding cannot swap a public address
for a private one between check and request.
"""

import asyncio
import ipaddress
import socket
import ssl
from collections.abc import Awaitable, Callable, Iterable, Sequence
from http import HTTPStatus
from typing import Final
from urllib.parse import urlsplit

import httpcore
import httpx
from httpcore import AsyncNetworkBackend, AsyncNetworkStream, ConnectError

from gorbusha.core.kernel.errors import AppError

Resolver = Callable[[str, int], Awaitable[Sequence[str]]]
type SocketOption = (
    tuple[int, int, int] | tuple[int, int, bytes | bytearray] | tuple[int, int, None, int]
)
WEBHOOK_TIMEOUT: Final = httpx.Timeout(10.0, connect=5.0)
MAX_CONNECTIONS: Final = 32


class WebhookGuard:
    """Accepts a public HTTPS receiver; every answer of its name must be public."""

    def __init__(self, resolver: Resolver | None = None) -> None:
        self._resolver = resolver or _resolve

    async def check(self, url: str) -> str:
        try:
            parts = urlsplit(url.strip())
        except ValueError as error:
            raise AppError("webhook_url_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
        if (
            parts.scheme != "https"
            or not parts.hostname
            or parts.username is not None
            or parts.password is not None
        ):
            raise AppError("webhook_url_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        port = parts.port or 443
        await resolve_public(parts.hostname, port, self._resolver)
        return url.strip()


async def resolve_public(host: str, port: int, resolver: Resolver | None = None) -> tuple[str, ...]:
    """Every address of the host, all public, or the refusal; DNS is resolved once."""
    if _is_ip(host):
        addresses: tuple[str, ...] = (host,)
    else:
        resolved = await (resolver or _resolve)(host, port)
        addresses = tuple(dict.fromkeys(str(value) for value in resolved))
    if not addresses:
        raise AppError("webhook_url_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    if not all(_public(address) for address in addresses):
        raise AppError("webhook_url_private", HTTPStatus.UNPROCESSABLE_ENTITY)
    return addresses


async def _resolve(host: str, port: int) -> Sequence[str]:
    loop = asyncio.get_running_loop()
    try:
        rows = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as error:
        raise AppError("webhook_url_invalid", HTTPStatus.UNPROCESSABLE_ENTITY) from error
    return tuple({str(row[4][0]) for row in rows})


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def _public(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            address = address.ipv4_mapped
        elif address.is_site_local:
            return False
    return address.is_global and not (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_multicast
        or address.is_reserved
        or address.is_unspecified
    )


class PublicNetworkBackend(AsyncNetworkBackend):
    """Connects only to addresses that were public at connection time."""

    def __init__(
        self, resolver: Resolver | None = None, delegate: AsyncNetworkBackend | None = None
    ) -> None:
        self._resolver = resolver
        self._delegate = delegate or httpcore.AnyIOBackend()

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,  # noqa: ASYNC109 — httpcore's backend contract
        local_address: str | None = None,
        socket_options: Iterable[SocketOption] | None = None,
    ) -> AsyncNetworkStream:
        addresses = await resolve_public(host, port, self._resolver)
        last: Exception | None = None
        for address in addresses:
            try:
                return await self._delegate.connect_tcp(
                    address,
                    port,
                    timeout=timeout,
                    local_address=local_address,
                    socket_options=socket_options,
                )
            except (OSError, ConnectError) as error:
                last = error
        raise ConnectError(str(last or "webhook_url_invalid")) from last

    async def connect_unix_socket(
        self,
        path: str,
        timeout: float | None = None,  # noqa: ASYNC109 — httpcore's backend contract
        socket_options: Iterable[SocketOption] | None = None,
    ) -> AsyncNetworkStream:
        del path, timeout, socket_options
        raise ConnectError("unix sockets are not allowed")

    async def sleep(self, seconds: float) -> None:
        await self._delegate.sleep(seconds)


def webhook_client(resolver: Resolver | None = None) -> httpx.AsyncClient:
    """An HTTP client whose connections are inspected and pinned by the SSRF backend."""
    transport = httpx.AsyncHTTPTransport(retries=0)
    pool = httpcore.AsyncConnectionPool(
        ssl_context=ssl.create_default_context(),
        max_connections=MAX_CONNECTIONS,
        max_keepalive_connections=16,
        keepalive_expiry=30.0,
        http1=True,
        http2=False,
        retries=0,
        network_backend=PublicNetworkBackend(resolver),
    )
    transport._pool = pool
    return httpx.AsyncClient(
        transport=transport,
        timeout=WEBHOOK_TIMEOUT,
        follow_redirects=False,
        trust_env=False,
    )
