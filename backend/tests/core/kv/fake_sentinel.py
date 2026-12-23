"""A sentinel that answers what the test tells it, over the real protocol.

The client under test speaks to it as to a real sentinel; which server it names, whether it
holds it down and whether it answers at all are the test's to change between two calls. The
real sentinels are exercised by the failover stand (`scripts/load/valkey/stand.sh`).
"""

import asyncio
import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from pydantic import SecretStr

from tests.core.db.tcp_proxy import LOOPBACK


class FakeSentinel:
    """One sentinel: the primary it names and the state it holds it in."""

    def __init__(self, primary_port: int) -> None:
        self.primary_port = primary_port
        self.epoch = 0
        self.flags = "master"
        self.answers = True
        self.asked = 0
        self.port = 0

    def url(self) -> SecretStr:
        """The address a process takes from `VALKEY_SENTINEL_URLS`."""
        return SecretStr(f"redis://reader:secret@{LOOPBACK}:{self.port}")

    async def serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """Answer commands until the client leaves."""
        try:
            with contextlib.suppress(ConnectionError, asyncio.IncompleteReadError):
                while True:
                    command = await read_command(reader)
                    if not self.answers:
                        continue
                    writer.write(self.reply(command))
                    await writer.drain()
        finally:
            writer.close()

    def reply(self, command: list[str]) -> bytes:
        """The answer to one command; only the primary's state has content."""
        match [word.upper() for word in command]:
            case ["HELLO", *_]:
                return b"%1\r\n+proto\r\n:3\r\n"
            case ["SENTINEL", "MASTER", _]:
                self.asked += 1
                return self._state()
            case _:
                return b"+OK\r\n"

    def _state(self) -> bytes:
        fields = {
            "name": "gorbusha",
            "ip": LOOPBACK,
            "port": str(self.primary_port),
            "flags": self.flags,
            "config-epoch": str(self.epoch),
        }
        words = [word for pair in fields.items() for word in pair]
        body = "".join(f"${len(word)}\r\n{word}\r\n" for word in words)
        return f"%{len(fields)}\r\n{body}".encode()


async def read_command(reader: asyncio.StreamReader) -> list[str]:
    """One command: an array of bulk strings."""
    count = int((await reader.readuntil(b"\r\n"))[1:])
    words: list[str] = []
    for _ in range(count):
        length = int((await reader.readuntil(b"\r\n"))[1:])
        words.append((await reader.readexactly(length + 2))[:-2].decode())
    return words


@asynccontextmanager
async def sentinels_naming(primary_port: int, count: int = 3) -> AsyncIterator[list[FakeSentinel]]:
    """Several sentinels that agree on the primary; closed after the block."""
    fakes = [FakeSentinel(primary_port) for _ in range(count)]
    servers = [await asyncio.start_server(fake.serve, LOOPBACK, 0) for fake in fakes]
    for fake, server in zip(fakes, servers, strict=True):
        fake.port = int(server.sockets[0].getsockname()[1])
    try:
        yield fakes
    finally:
        for server in servers:
            server.close()
            server.close_clients()
            await server.wait_closed()
