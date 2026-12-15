"""A mailbox for the mail tests: the account, its rows and an IMAP server in memory."""

import imaplib
import uuid
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from typing import cast

import httpx
from cryptography.fernet import Fernet
from prometheus_client import CollectorRegistry
from pydantic import SecretStr
from redis.asyncio import Redis

from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.kv.locks import DistributedLocks
from gorbusha.core.kv.metrics import KeyValueMetrics
from gorbusha.features.mail.application.mailbox_access import MailboxGate
from gorbusha.features.mail.infrastructure.imap import (
    Credentials,
    FolderState,
    ImapClient,
    ImapSession,
)
from gorbusha.features.mail.infrastructure.imap_replies import RemoteFolder, RemoteMessage
from gorbusha.features.mail.infrastructure.records import Mailbox
from gorbusha.features.mail.infrastructure.utf7 import decode_folder
from gorbusha.features.mail.settings import TimewebMailSettings
from tests.features.orders.test_send import seed
from tests.harness.database_access import DatabaseAccess

ADDRESS = "shop@x-trajectory.ru"


@dataclass
class ServerFolder:
    """One folder of the in-memory server."""

    name: str
    role: str
    uid_validity: int = 1
    next_uid: int = 1
    messages: dict[int, tuple[set[str], bytes]] = field(default_factory=dict)

    def add(self, raw: bytes, flags: Iterable[str] = ()) -> int:
        uid = self.next_uid
        self.messages[uid] = (set(flags), raw)
        self.next_uid += 1
        return uid


@dataclass
class Server:
    """The mailbox's folders as the server holds them."""

    folders: dict[str, ServerFolder]
    selected: str = "INBOX"
    commands: list[str] = field(default_factory=list)


class MemorySession(ImapSession):
    """An IMAP session over the in-memory server."""

    def __init__(self, server: Server) -> None:
        super().__init__(cast(imaplib.IMAP4_SSL, None))
        self._server = server

    def _folder(self) -> ServerFolder:
        return self._server.folders[self._server.selected]

    def folders(self) -> list[RemoteFolder]:
        folders = self._server.folders.items()
        return [RemoteFolder(name, decode_folder(name), item.role) for name, item in folders]

    def select(self, folder: str, *, readonly: bool = True) -> FolderState:
        del readonly
        self._server.selected = folder
        item = self._folder()
        return FolderState(item.uid_validity, item.next_uid, len(item.messages))

    def uids_after(self, last_uid: int) -> list[int]:
        return sorted(uid for uid in self._folder().messages if uid > last_uid)

    def fetch(self, uids: Iterable[int]) -> list[RemoteMessage]:
        self._server.commands.append("FETCH BODY.PEEK[]")
        found = []
        for uid in uids:
            flags, raw = self._folder().messages[uid]
            found.append(RemoteMessage(uid, frozenset(flags), len(raw), raw))
        return found

    def flags(self, first_uid: int) -> dict[int, frozenset[str]]:
        return {
            uid: frozenset(flags)
            for uid, (flags, _) in self._folder().messages.items()
            if uid >= first_uid
        }

    def store(self, uid: int, flag: str, *, on: bool) -> None:
        flags = self._folder().messages[uid][0]
        if on:
            flags.add(flag)
        else:
            flags.discard(flag)

    def move(self, uid: int, target: str) -> int | None:
        flags, raw = self._folder().messages.pop(uid)
        return self._server.folders[target].add(raw, flags)

    def expunge(self) -> None:
        folder = self._folder()
        for uid in [uid for uid, (flags, _) in folder.messages.items() if "\\Deleted" in flags]:
            del folder.messages[uid]

    def append(self, folder: str, raw: bytes, flags: str) -> None:
        self._server.folders[folder].add(raw, {flags.strip("()")})

    def create(self, folder: str) -> None:
        self._server.folders[folder] = ServerFolder(folder, "other")

    def rename(self, folder: str, target: str) -> None:
        # Как настоящий сервер: вложенные папки переезжают вместе с родителем.
        for name in [
            name for name in self._server.folders if name == folder or name.startswith(f"{folder}/")
        ]:
            moved = self._server.folders.pop(name)
            moved.name = target + name[len(folder) :]
            self._server.folders[moved.name] = moved

    def delete(self, folder: str) -> None:
        del self._server.folders[folder]


class MemoryClient(ImapClient):
    """Runs sessions against the in-memory server in a worker thread, as the real one does."""

    def __init__(self, server: Server) -> None:
        super().__init__(Credentials("imap.test", 993, ADDRESS, "secret"))
        self._server = server

    def run_blocking[T](self, work: Callable[[ImapSession], T]) -> T:
        return work(MemorySession(self._server))


class MemoryGate(MailboxGate):
    """The mailbox gate whose IMAP is the in-memory server."""

    def __init__(self, db: DatabaseAccess, server: Server, locks: DistributedLocks) -> None:
        super().__init__(
            db.transactions,
            TimewebMailSettings(
                timeweb_token=SecretStr("t"), timeweb_mail_domain="x-trajectory.ru"
            ),
            FernetKeyRing(SecretStr(Fernet.generate_key().decode())),
            httpx.AsyncClient(),
            locks,
        )
        self._server = server

    async def imap[T](self, org_id: uuid.UUID, work: Callable[[ImapClient], Awaitable[T]]) -> T:
        del org_id
        return await work(MemoryClient(self._server))


def locks_of(valkey: Redis) -> DistributedLocks:
    return DistributedLocks(valkey, KeyValueMetrics(CollectorRegistry()))


def server() -> Server:
    return Server(
        folders={
            "INBOX": ServerFolder("INBOX", "inbox"),
            "Sent": ServerFolder("Sent", "sent"),
            "Archive": ServerFolder("Archive", "archive"),
            "Trash": ServerFolder("Trash", "trash"),
        }
    )


def email(subject: str, body: str, **headers: str | int) -> bytes:
    """A message as a sender's client writes it."""
    message = EmailMessage()
    message["From"] = str(headers.pop("sender", "Анна <anna@example.com>"))
    message["To"] = str(headers.pop("to", ADDRESS))
    message["Subject"] = subject
    minutes = int(headers.pop("ago", 5))
    message["Date"] = (datetime.now(UTC) - timedelta(minutes=minutes)).strftime(
        "%a, %d %b %Y %H:%M:%S +0000"
    )
    for name, value in headers.items():
        message[name.replace("_", "-")] = str(value)
    message.set_content(body)
    return message.as_bytes()


async def account(db: DatabaseAccess) -> tuple[uuid.UUID, uuid.UUID]:
    """An account with a ready mailbox."""
    store, user, _ = await seed(db)
    async with db.transactions.begin(TenancyScope(org_id=store)) as session:
        session.add(
            Mailbox(
                id=uuid.uuid4(),
                org_id=store,
                created_by=user,
                address=ADDRESS,
                local_part="shop",
                password_ciphertext=b"x",
                status="ready",
                imap_host="imap.test",
                imap_port=993,
                smtp_host="smtp.test",
                smtp_port=465,
            )
        )
    return store, user
