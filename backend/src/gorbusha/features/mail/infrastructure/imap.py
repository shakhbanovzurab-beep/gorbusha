"""The IMAP side of an account mailbox: folders, new messages, flags and the sent copy.

Blocking `imaplib` calls run in a worker thread; the caller stores what they return. The
password is only held for the duration of one operation.
"""

import asyncio
import imaplib
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Final

TIMEOUT: Final = 20
SPECIAL: Final[dict[str, str]] = {
    "\\inbox": "inbox",
    "\\sent": "sent",
    "\\drafts": "drafts",
    "\\trash": "trash",
    "\\junk": "spam",
    "\\spam": "spam",
    "\\archive": "archive",
}
FLAG_RE: Final = re.compile(rb"FLAGS \(([^)]*)\)")
LIST_RE: Final = re.compile(rb'^\((?P<flags>[^)]*)\)\s+"(?P<sep>[^"]*)"\s+"?(?P<name>.*?)"?$')


@dataclass(frozen=True, slots=True)
class RemoteFolder:
    """One folder the server lists, and the role its flags give it."""

    name: str
    role: str


@dataclass(frozen=True, slots=True)
class RemoteMessage:
    """A fetched message: its UID, flags, size and raw bytes."""

    uid: int
    flags: tuple[str, ...]
    size: int
    raw: bytes


class ImapClient:
    """One short-lived IMAP session for the account's mailbox."""

    def __init__(self, host: str, port: int, address: str, password: str) -> None:
        self._host = host
        self._port = port
        self._address = address
        self._password = password

    async def folders(self) -> tuple[RemoteFolder, ...]:
        return await asyncio.to_thread(self._folders)

    async def fetch_new(
        self, folder: str, last_uid: int, limit: int = 200
    ) -> tuple[RemoteMessage, ...]:
        return await asyncio.to_thread(self._fetch_new, folder, last_uid, limit)

    async def flags(self, folder: str, uid: int, name: str, *, on: bool) -> None:
        await asyncio.to_thread(self._flags, folder, uid, name, on=on)

    async def move(self, folder: str, uid: int, target: str) -> None:
        """Copy a message into the target folder and mark the source deleted."""
        await asyncio.to_thread(self._move, folder, uid, target)

    async def append_sent(self, folder: str, raw: bytes) -> None:
        await asyncio.to_thread(self._append, folder, raw)

    def _connect(self) -> imaplib.IMAP4_SSL:
        client = imaplib.IMAP4_SSL(self._host, self._port, timeout=TIMEOUT)
        client.login(self._address, self._password)
        return client

    def _folders(self) -> tuple[RemoteFolder, ...]:
        with self._connect() as client:
            status, rows = client.list()
        if status != "OK":
            return ()
        found: list[RemoteFolder] = []
        for row in rows or ():
            if not isinstance(row, bytes):
                continue
            match = LIST_RE.match(row)
            if match is None:
                continue
            flags = match.group("flags").decode(errors="ignore").lower()
            name = match.group("name").decode(errors="replace").strip()
            role = next((role for flag, role in SPECIAL.items() if flag in flags), "other")
            found.append(RemoteFolder(name, "inbox" if name.lower() == "inbox" else role))
        return tuple(found)

    def _fetch_new(self, folder: str, last_uid: int, limit: int) -> tuple[RemoteMessage, ...]:
        with self._connect() as client:
            status, _ = client.select(_quote(folder), readonly=False)
            if status != "OK":
                return ()
            if last_uid > 0:
                status, data = client.uid("SEARCH", f"UID {last_uid + 1}:*")
            else:
                status, data = client.uid("SEARCH", "ALL")
            if status != "OK" or not data or data[0] is None:
                return ()
            uids = [int(part) for part in data[0].split() if part.isdigit()]
            uids = uids[-limit:] if last_uid == 0 else uids[:limit]
            found: list[RemoteMessage] = []
            for uid in uids:
                status, parts = client.uid("FETCH", str(uid), "(RFC822 FLAGS)")
                if status != "OK":
                    continue
                raw, flags = _fetched(parts)
                if raw is not None and not _deleted(flags):
                    found.append(RemoteMessage(uid, flags, len(raw), raw))
        return tuple(found)

    def _flags(self, folder: str, uid: int, name: str, *, on: bool) -> None:
        with self._connect() as client:
            client.select(_quote(folder))
            client.uid("STORE", str(uid), "+FLAGS" if on else "-FLAGS", f"({name})")

    def _move(self, folder: str, uid: int, target: str) -> None:
        with self._connect() as client:
            client.select(_quote(folder))
            client.uid("COPY", str(uid), _quote(target))
            client.uid("STORE", str(uid), "+FLAGS", "(\\Deleted)")
            status, _ = client.uid("EXPUNGE", str(uid))
            if status != "OK":
                client.expunge()

    def _append(self, folder: str, raw: bytes) -> None:
        with self._connect() as client:
            client.append(
                _quote(folder),
                "\\Seen",
                imaplib.Time2Internaldate(datetime.now(UTC)),
                raw,
            )


def _deleted(flags: tuple[str, ...]) -> bool:
    return any(flag.lower() == "\\deleted" for flag in flags)


def _fetched(parts: object) -> tuple[bytes | None, tuple[str, ...]]:
    """The raw bytes and flags of one UID FETCH answer, in the shape imaplib gives."""
    if not isinstance(parts, (list, tuple)):
        return None, ()
    raw: bytes | None = None
    flags: tuple[str, ...] = ()
    for part in parts:
        if not isinstance(part, tuple) or len(part) != 2:
            continue
        head, body = part
        if isinstance(body, bytes):
            raw = body
        if isinstance(head, bytes):
            match = FLAG_RE.search(head)
            if match:
                flags = tuple(
                    item.decode(errors="ignore") for item in match.group(1).split() if item
                )
    return raw, flags


def _quote(folder: str) -> str:
    return '"' + folder.replace("\\", "\\\\").replace('"', '\\"') + '"'
