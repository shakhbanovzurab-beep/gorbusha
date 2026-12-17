"""Rows and value shapes written by the mail sync store."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from gorbusha.core.kernel.ids import new_id
from gorbusha.features.mail.domain.parsing import ParsedAttachment, ParsedMessage, has_files
from gorbusha.features.mail.infrastructure.imap_replies import RemoteMessage
from gorbusha.features.mail.infrastructure.message_records import Attachment, Message


@dataclass(frozen=True, slots=True)
class StoredFolder:
    id: UUID
    remote_name: str
    role: str
    uid_validity: int | None
    last_uid: int


@dataclass(frozen=True, slots=True)
class FlagWindow:
    """The server's flags of a folder's newest messages, from `first_uid` up to `uid_next`."""

    first_uid: int
    uid_next: int | None
    flags: Mapping[int, frozenset[str]]


@dataclass(frozen=True, slots=True)
class FolderCursor:
    """Where a pass left a folder: its UIDVALIDITY, UIDNEXT and the highest UID it listed."""

    uid_validity: int | None
    uid_next: int | None
    listed_up_to: int


def message_row(  # noqa: PLR0913, PLR0917 — one argument per stored message column
    org_id: UUID,
    folder_id: UUID,
    remote: RemoteMessage,
    message_id: UUID,
    parsed: ParsedMessage,
    lowered: set[str],
) -> Message:
    return Message(
        id=message_id,
        org_id=org_id,
        folder_id=folder_id,
        uid=remote.uid,
        message_id=parsed.message_id,
        in_reply_to=parsed.in_reply_to,
        reference_ids=parsed.reference_ids,
        thread_key=parsed.thread_key,
        subject=parsed.subject,
        from_name=parsed.from_name,
        from_address=parsed.from_address,
        to_addresses=[{"name": a.name, "address": a.address} for a in parsed.to],
        cc_addresses=[{"name": a.name, "address": a.address} for a in parsed.cc],
        sent_at=parsed.sent_at,
        received_at=datetime.now(UTC),
        size_bytes=min(remote.size, 2_000_000_000),
        seen="\\seen" in lowered,
        starred="\\flagged" in lowered,
        answered="\\answered" in lowered,
        draft="\\draft" in lowered,
        bulk=parsed.bulk,
        has_attachments=has_files(parsed),
        snippet=parsed.snippet,
        body_text=parsed.body_text,
        body_html=parsed.body_html,
    )


def attachment_row(org_id: UUID, message_id: UUID, item: ParsedAttachment, key: str) -> Attachment:
    return Attachment(
        id=new_id(),
        org_id=org_id,
        message_id=message_id,
        filename=item.filename,
        content_type=item.content_type,
        size_bytes=len(item.content),
        object_key=key,
        content_id=item.content_id,
    )


def attachment_key(org_id: UUID, message_id: UUID, attachment_id: str, filename: str) -> str:
    """The bucket key of one attachment, with a filename safe for a URL path."""
    safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in filename)[:100]
    return f"mail/{org_id}/{message_id}/{attachment_id}/{safe}"
