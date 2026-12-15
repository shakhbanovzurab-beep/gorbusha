"""Reading `imaplib`'s replies: folder lists, fetched messages, flags and COPYUID."""

import re
from dataclasses import dataclass
from typing import Final

from gorbusha.features.mail.infrastructure.utf7 import decode_folder

SPECIAL: Final[dict[str, str]] = {
    "\\inbox": "inbox",
    "\\sent": "sent",
    "\\drafts": "drafts",
    "\\trash": "trash",
    "\\junk": "spam",
    "\\spam": "spam",
    "\\archive": "archive",
}
# Серверы без SPECIAL-USE называют папки по-своему: роли по их обычным именам.
NAMED_ROLES: Final[dict[str, str]] = {
    "inbox": "inbox",
    "sent": "sent",
    "sent items": "sent",
    "sent messages": "sent",
    "drafts": "drafts",
    "trash": "trash",
    "deleted items": "trash",
    "spam": "spam",
    "junk": "spam",
    "archive": "archive",
}
LIST_RE: Final = re.compile(rb'^\((?P<flags>[^)]*)\)\s+(?:"(?P<sep>[^"]*)"|NIL)\s+(?P<name>.+)$')
FLAGS_RE: Final = re.compile(rb"FLAGS \(([^)]*)\)")
UID_RE: Final = re.compile(rb"UID (\d+)")
COPYUID_RE: Final = re.compile(rb"COPYUID \d+ [\d:,]+ (\d+)")
LITERAL_RE: Final = re.compile(rb"^\{\d+\}$")


@dataclass(frozen=True, slots=True)
class RemoteFolder:
    """One selectable folder the server lists: its server name, readable name and role."""

    remote_name: str
    name: str
    role: str
    separator: str = "/"


@dataclass(frozen=True, slots=True)
class RemoteMessage:
    """A fetched message: its UID, flags, size and raw bytes."""

    uid: int
    flags: frozenset[str]
    size: int
    raw: bytes


def folder_of(row: object) -> RemoteFolder | None:
    """A LIST row as a folder; None for a row that cannot be selected or read."""
    line = _list_line(row)
    match = None if line is None else LIST_RE.match(line.strip())
    if match is None:
        return None
    flags = match.group("flags").decode(errors="ignore").lower()
    if "\\noselect" in flags or "\\nonexistent" in flags:
        return None
    remote = _unquoted(match.group("name").strip()).decode(errors="replace")
    name = decode_folder(remote)
    separator = match.group("sep").decode() if match.group("sep") else "/"
    role = _role(flags, remote, name.rsplit(separator, 1)[-1])
    shown = "INBOX" if role == "inbox" and remote.upper() == "INBOX" else name
    return RemoteFolder(remote, shown, role, separator[:4] or "/")


def _list_line(row: object) -> bytes | None:
    """The LIST line; a name sent as a literal is put back in quotes."""
    if isinstance(row, tuple) and len(row) == 2 and isinstance(row[0], bytes):
        # Имя литералом: `(\\HasNoChildren) "/" {12}` и само имя отдельной строкой.
        head: bytes = row[0]
        literal = bytes(row[1])
        return head.rsplit(b" ", 1)[0] + b' "' + literal + b'"'
    return row if isinstance(row, bytes) else None


def _unquoted(name: bytes) -> bytes:
    if name.startswith(b'"') and name.endswith(b'"'):
        return name[1:-1].replace(b'\\"', b'"').replace(b"\\\\", b"\\")
    return name


def _role(flags: str, remote: str, leaf: str) -> str:
    """The folder's role: INBOX, its SPECIAL-USE flag, else its usual name."""
    if remote.upper() == "INBOX":
        return "inbox"
    special = next((role for flag, role in SPECIAL.items() if flag in flags), None)
    return special or NAMED_ROLES.get(leaf.casefold(), "other")


def flags_of(head: bytes) -> frozenset[str]:
    """The flags in one FETCH answer line."""
    match = FLAGS_RE.search(head)
    if match is None:
        return frozenset()
    return frozenset(item.decode(errors="ignore") for item in match.group(1).split() if item)


def fetched_messages(parts: object) -> list[RemoteMessage]:
    """Every message of a `UID FETCH (UID FLAGS RFC822.SIZE BODY.PEEK[])` answer."""
    found: list[RemoteMessage] = []
    if not isinstance(parts, list):
        return found
    for part in parts:
        if not isinstance(part, tuple) or len(part) != 2:
            continue
        head, body = part
        if not isinstance(head, bytes) or not isinstance(body, bytes):
            continue
        uid = UID_RE.search(head)
        if uid is None:
            continue
        flags = flags_of(head)
        if any(flag.lower() == "\\deleted" for flag in flags):
            continue
        found.append(RemoteMessage(int(uid.group(1)), flags, len(body), body))
    return found


def fetched_flags(parts: object) -> dict[int, frozenset[str]]:
    """UID → flags of a `UID FETCH (UID FLAGS)` answer."""
    found: dict[int, frozenset[str]] = {}
    if not isinstance(parts, list):
        return found
    for part in parts:
        line = part[0] if isinstance(part, tuple) else part
        if not isinstance(line, bytes):
            continue
        uid = UID_RE.search(line)
        if uid is not None:
            found[int(uid.group(1))] = flags_of(line)
    return found


def copied_uid(responses: object) -> int | None:
    """The new UID in the target folder from a COPYUID response code (UIDPLUS)."""
    for item in responses if isinstance(responses, list) else [responses]:
        if isinstance(item, bytes) and (match := COPYUID_RE.search(item)):
            return int(match.group(1))
    return None


def quote(folder: str) -> str:
    """A folder name as an IMAP quoted string."""
    return '"' + folder.replace("\\", "\\\\").replace('"', '\\"') + '"'
