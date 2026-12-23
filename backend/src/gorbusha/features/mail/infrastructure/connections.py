"""The transport check: the mailbox's password opens IMAP and SMTP (G8.11)."""

import asyncio
import imaplib
import smtplib
from dataclasses import dataclass
from typing import Final

from gorbusha.features.mail.infrastructure.tls import mail_tls

TIMEOUT: Final = 10
IMAP_UNREACHABLE: Final = "imap_unreachable"
SMTP_UNREACHABLE: Final = "smtp_unreachable"


class MailboxUnreachableError(Exception):
    """A transport refused the mailbox; `code` says which one."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class MailboxTransport:
    """The mailbox and the two servers its password must open."""

    address: str
    password: str
    imap_host: str
    imap_port: int
    smtp_host: str
    smtp_port: int


async def check_transports(target: MailboxTransport) -> str | None:
    """Prove IMAP opens the mailbox; SMTP is best-effort and returns its refusal code."""
    await asyncio.to_thread(
        _imap, target.address, target.password, target.imap_host, target.imap_port
    )
    try:
        await asyncio.to_thread(
            _smtp, target.address, target.password, target.smtp_host, target.smtp_port
        )
    except MailboxUnreachableError as error:
        return error.code
    return None


def _imap(address: str, password: str, host: str, port: int) -> None:
    try:
        with imaplib.IMAP4_SSL(host, port, ssl_context=mail_tls(), timeout=TIMEOUT) as mailbox:
            mailbox.login(address, password)
            mailbox.logout()
    except (OSError, imaplib.IMAP4.error, smtplib.SMTPException) as error:
        raise MailboxUnreachableError(IMAP_UNREACHABLE) from error


def _smtp(address: str, password: str, host: str, port: int) -> None:
    try:
        with smtplib.SMTP_SSL(host, port, timeout=TIMEOUT, context=mail_tls()) as smtp:
            smtp.login(address, password)
    except (OSError, smtplib.SMTPException) as error:
        raise MailboxUnreachableError(SMTP_UNREACHABLE) from error
