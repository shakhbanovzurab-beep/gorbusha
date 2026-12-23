"""The IMAP side of an account mailbox: one login per session, many commands (ADR 0100).

`imaplib` blocks, so a whole session runs in a worker thread (`ImapClient.run`). Fetches use
`BODY.PEEK[]`: reading the mailbox never marks a message seen on the server. Every failure
becomes `MailboxAuthError` (the password was refused) or `ImapUnavailableError` (network,
server or protocol): nothing is swallowed.
"""

import asyncio
import imaplib
import socket
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

from gorbusha.features.mail.infrastructure.imap_replies import (
    RemoteFolder,
    RemoteMessage,
    copied_uid,
    fetched_flags,
    fetched_messages,
    folder_of,
    quote,
)
from gorbusha.features.mail.infrastructure.tls import mail_tls

TIMEOUT: Final = 30
FETCH_BATCH: Final = 25
CHANGES: Final = frozenset({"EXISTS", "EXPUNGE", "FETCH", "RECENT", "VANISHED"})


class ImapUnavailableError(Exception):
    """The server, the network or the protocol failed; the operation may be retried."""


class MailboxAuthError(Exception):
    """The server refused the mailbox's password."""


@dataclass(frozen=True, slots=True)
class FolderState:
    """A selected folder: its UIDVALIDITY, the next UID and how many messages it holds."""

    uid_validity: int | None
    uid_next: int | None
    exists: int


@dataclass(frozen=True, slots=True)
class Credentials:
    """Where and as whom one session logs in."""

    host: str
    port: int
    address: str
    password: str


class ImapSession:
    """An open, logged-in IMAP connection; used only inside `ImapClient.run`."""

    def __init__(self, connection: imaplib.IMAP4_SSL) -> None:
        self._imap = connection

    def folders(self) -> list[RemoteFolder]:
        status, rows = self._imap.list()
        _ok(status, "LIST")
        return [found for row in rows or () if (found := folder_of(row)) is not None]

    def select(self, folder: str, *, readonly: bool = True) -> FolderState:
        status, data = self._imap.select(quote(folder), readonly=readonly)
        _ok(status, "SELECT")
        exists = int(data[0]) if data and isinstance(data[0], bytes) and data[0].isdigit() else 0
        return FolderState(
            _number(self._imap.response("UIDVALIDITY")),
            _number(self._imap.response("UIDNEXT")),
            exists,
        )

    def uids_after(self, last_uid: int) -> list[int]:
        status, data = self._imap.uid("SEARCH", f"UID {last_uid + 1}:*")
        _ok(status, "SEARCH")
        found = [int(part) for part in (data[0] or b"").split() if part.isdigit()]
        # «N:*» всегда отдаёт последнее письмо, даже если его UID не больше N.
        return sorted(uid for uid in found if uid > last_uid)

    def fetch(self, uids: Iterable[int]) -> list[RemoteMessage]:
        found: list[RemoteMessage] = []
        ordered = list(uids)
        for start in range(0, len(ordered), FETCH_BATCH):
            batch = ",".join(str(uid) for uid in ordered[start : start + FETCH_BATCH])
            status, parts = self._imap.uid("FETCH", batch, "(UID FLAGS RFC822.SIZE BODY.PEEK[])")
            _ok(status, "FETCH")
            found.extend(fetched_messages(parts))
        return found

    def flags(self, first_uid: int) -> dict[int, frozenset[str]]:
        status, parts = self._imap.uid("FETCH", f"{max(first_uid, 1)}:*", "(UID FLAGS)")
        _ok(status, "FETCH FLAGS")
        return fetched_flags(parts)

    def store(self, uid: int, flag: str, *, on: bool) -> None:
        status, _ = self._imap.uid("STORE", str(uid), "+FLAGS" if on else "-FLAGS", f"({flag})")
        _ok(status, "STORE")

    def move(self, uid: int, target: str) -> int | None:
        """Move one message; its UID in the target when the server tells it (UIDPLUS)."""
        if "MOVE" in self._imap.capabilities:
            status, _ = self._imap.uid("MOVE", str(uid), quote(target))
            _ok(status, "MOVE")
            return copied_uid(self._imap.response("COPYUID")[1])
        status, data = self._imap.uid("COPY", str(uid), quote(target))
        _ok(status, "COPY")
        new_uid = copied_uid(data)
        self.store(uid, "\\Deleted", on=True)
        if "UIDPLUS" in self._imap.capabilities:
            status, _ = self._imap.uid("EXPUNGE", str(uid))
        else:
            status, _ = self._imap.expunge()
        _ok(status, "EXPUNGE")
        return new_uid

    def expunge(self) -> None:
        status, _ = self._imap.expunge()
        _ok(status, "EXPUNGE")

    def append(self, folder: str, raw: bytes, flags: str) -> None:
        moment = imaplib.Time2Internaldate(datetime.now(UTC))
        status, _ = self._imap.append(quote(folder), flags, moment, raw)
        _ok(status, "APPEND")

    def create(self, folder: str) -> None:
        status, _ = self._imap.create(quote(folder))
        _ok(status, "CREATE")
        self._imap.subscribe(quote(folder))

    def rename(self, folder: str, target: str) -> None:
        status, _ = self._imap.rename(quote(folder), quote(target))
        _ok(status, "RENAME")

    def delete(self, folder: str) -> None:
        status, _ = self._imap.delete(quote(folder))
        _ok(status, "DELETE")

    def idle(self, seconds: int) -> bool:
        """Wait in IDLE on the selected folder; whether the server reported a change."""
        if "IDLE" not in self._imap.capabilities:
            return False
        with self._imap.idle(duration=seconds) as idler:
            for kind, _ in idler:
                if kind in CHANGES:
                    return True
        return False

    def abort(self) -> None:
        """Break a blocking read from another thread: IDLE returns with an error."""
        connection = self._imap.sock
        if connection is not None:
            try:
                connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                # Сокет уже закрыт сервером: читать из него и так нечего.
                return


class ImapClient:
    """Opens sessions for one mailbox; the password lives as long as the client."""

    def __init__(self, credentials: Credentials) -> None:
        self._credentials = credentials

    async def run[T](self, work: Callable[[ImapSession], T]) -> T:
        """Log in, do `work` in a worker thread, log out."""
        return await asyncio.to_thread(self.run_blocking, work)

    def run_blocking[T](self, work: Callable[[ImapSession], T]) -> T:
        """The same session in the calling thread: for the IDLE watcher's own thread."""
        target = self._credentials
        try:
            with imaplib.IMAP4_SSL(
                target.host, target.port, ssl_context=mail_tls(), timeout=TIMEOUT
            ) as connection:
                try:
                    connection.login(target.address, target.password)
                except imaplib.IMAP4.abort:
                    raise
                except imaplib.IMAP4.error as error:
                    # NO на LOGIN — отказ в пароле; обрыв связи (abort) — это сеть.
                    raise MailboxAuthError(type(error).__name__) from error
                return work(ImapSession(connection))
        except MailboxAuthError:
            raise
        except (imaplib.IMAP4.error, OSError, EOFError, ValueError) as error:
            raise ImapUnavailableError(type(error).__name__) from error


def _ok(status: str, command: str) -> None:
    if status != "OK":
        raise imaplib.IMAP4.error(f"{command} {status}")


def _number(response: tuple[str, list[bytes | None]]) -> int | None:
    values = response[1]
    value = values[0] if values else None
    return int(value) if isinstance(value, bytes) and value.isdigit() else None
