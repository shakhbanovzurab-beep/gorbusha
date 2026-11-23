"""The webhook SSRF guard: HTTPS, a public DNS answer and no credentials (G5.5)."""

import asyncio
import ipaddress
import socket
from collections.abc import Awaitable, Callable, Sequence
from http import HTTPStatus
from urllib.parse import urlsplit

from gorbusha.core.kernel.errors import AppError

Resolver = Callable[[str, int], Awaitable[Sequence[str]]]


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
        host = parts.hostname
        addresses = [host] if _is_ip(host) else list(await self._resolver(host, port))
        if not addresses or not all(_public(address) for address in addresses):
            raise AppError("webhook_url_private", HTTPStatus.UNPROCESSABLE_ENTITY)
        return url.strip()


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
    return address.is_global and not (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_multicast
        or address.is_reserved
        or address.is_unspecified
    )
