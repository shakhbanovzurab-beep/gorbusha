"""The mailbox's password goes only to a server whose certificate is trusted.

A server with a certificate of its own making stands in for whoever could sit between Gorbusha
and the mail provider: the connection must end before the login is sent.
"""

import asyncio
import datetime
import ssl
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from ipaddress import ip_address
from pathlib import Path

import pytest
import pytest_asyncio
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from gorbusha.features.mail.infrastructure.connections import (
    MailboxTransport,
    MailboxUnreachableError,
    check_transports,
)
from gorbusha.features.mail.infrastructure.imap import (
    Credentials,
    ImapClient,
    ImapUnavailableError,
)

HOST = "127.0.0.1"
PASSWORD = "mailbox-password"


@dataclass
class Impostor:
    """A TLS server that greets like a mail server and keeps everything it is told."""

    port: int = 0
    heard: list[bytes] = field(default_factory=list)

    async def serve(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        writer.write(b"* OK IMAP4rev1 ready\r\n")
        while line := await reader.readline():
            self.heard.append(line)
            tag = line.split(b" ", 1)[0]
            writer.write(b"* CAPABILITY IMAP4rev1\r\n" + tag + b" OK done\r\n")
        writer.close()


def self_signed(folder: Path) -> ssl.SSLContext:
    """The server's context over a certificate no authority has signed."""
    key = ec.generate_private_key(ec.SECP384R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "impostor")])
    now = datetime.datetime.now(datetime.UTC)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ip_address(HOST))]), critical=False
        )
        .sign(key, hashes.SHA256())
    )
    path = folder / "impostor.pem"
    path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        + certificate.public_bytes(serialization.Encoding.PEM)
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(path)
    return context


@pytest_asyncio.fixture
async def impostor(tmp_path: Path) -> AsyncIterator[Impostor]:
    """The server on a free port of this machine."""
    found = Impostor()
    server = await asyncio.start_server(found.serve, HOST, 0, ssl=self_signed(tmp_path))
    found.port = server.sockets[0].getsockname()[1]
    async with server:
        yield found


async def test_a_session_is_not_opened_with_an_untrusted_server(impostor: Impostor) -> None:
    client = ImapClient(Credentials(HOST, impostor.port, "box@example.com", PASSWORD))
    with pytest.raises(ImapUnavailableError):
        await client.run(lambda session: session.folders())
    assert impostor.heard == []


async def test_connecting_a_mailbox_does_not_send_the_password_to_an_untrusted_server(
    impostor: Impostor,
) -> None:
    target = MailboxTransport("box@example.com", PASSWORD, HOST, impostor.port, HOST, impostor.port)
    with pytest.raises(MailboxUnreachableError):
        await check_transports(target)
    assert impostor.heard == []
