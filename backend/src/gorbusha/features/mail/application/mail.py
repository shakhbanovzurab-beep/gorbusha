"""The account mailbox over IMAP and SMTP: sync, list, read, flags and send (G8.12)."""

from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from email import message_from_bytes, policy
from http import HTTPStatus
from typing import Final
from uuid import UUID

import aiosmtplib
from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.port import Disposition, ObjectStorage
from gorbusha.features.files.contracts import FILE_READER, FileUnreadableError
from gorbusha.features.mail.application.insights import (
    MailInsight,
    MailInsightSummary,
    insight_of,
    summary_of,
)
from gorbusha.features.mail.domain.parsing import (
    OutgoingMessage,
    ParsedAttachment,
    parse_message,
    sent_message,
)
from gorbusha.features.mail.infrastructure.imap import ImapClient, RemoteFolder
from gorbusha.features.mail.infrastructure.message_records import Attachment, Folder, Message
from gorbusha.features.mail.infrastructure.records import Mailbox
from gorbusha.features.mail.settings import TimewebMailSettings
from gorbusha.features.workspaces.contracts import Viewer

MAX_ATTACHMENTS: Final = 20
MAX_ATTACHMENT_BYTES: Final = 25_000_000
SENT_FOLDER: Final = "Sent"


@dataclass(frozen=True, slots=True)
class FolderFacts:
    id: UUID
    name: str
    role: str
    unread: int
    total: int


@dataclass(frozen=True, slots=True)
class AddressFacts:
    name: str
    address: str


@dataclass(frozen=True, slots=True)
class MessageFacts:
    id: UUID
    folder_id: UUID
    subject: str
    from_name: str
    from_address: str
    to: tuple[AddressFacts, ...]
    cc: tuple[AddressFacts, ...]
    sent_at: datetime
    snippet: str
    seen: bool
    starred: bool
    has_attachments: bool


@dataclass(frozen=True, slots=True)
class AttachmentFacts:
    id: UUID
    filename: str
    content_type: str
    size_bytes: int


@dataclass(frozen=True, slots=True)
class MessageDetail:
    summary: MessageFacts
    body_text: str
    body_html: str | None
    attachments: tuple[AttachmentFacts, ...]


@dataclass(frozen=True, slots=True)
class SendRequest:
    to: tuple[str, ...]
    cc: tuple[str, ...]
    subject: str
    text: str
    html: str | None
    file_ids: tuple[UUID, ...]


@dataclass(frozen=True, slots=True)
class FlagChange:
    """What a change asks of the message; None leaves that flag alone."""

    seen: bool | None = None
    starred: bool | None = None
    deleted: bool | None = None


@dataclass(frozen=True, slots=True)
class FlagTarget:
    """The server folder and UID whose flag changes."""

    home: Home
    org_id: UUID
    folder: str
    uid: int
    flag: str
    on: bool


@dataclass(frozen=True, slots=True)
class SyncResult:
    folders: int
    messages: int


@dataclass(frozen=True, slots=True)
class MailParts:
    """What the mail service reads: provider settings, the key ring, storage and ports."""

    settings: TimewebMailSettings
    keys: FernetKeyRing | None
    objects: Mapping[Home, ObjectStorage]
    ports: PortDirectory
    clock: Callable[[], datetime]


class Mail:
    """The account's mailbox: its folders, messages and outgoing mail."""

    def __init__(self, transactions: HomeTransactions, parts: MailParts) -> None:
        self._transactions = transactions
        self._settings = parts.settings
        self._keys = parts.keys
        self._objects = parts.objects
        self._ports = parts.ports
        self._clock = parts.clock

    async def folders(self, home: Home, org_id: UUID) -> tuple[FolderFacts, ...]:
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            rows = list(
                await session.scalars(
                    select(Folder).where(Folder.org_id == org_id).order_by(Folder.role, Folder.name)
                )
            )
        return tuple(FolderFacts(row.id, row.name, row.role, row.unread, row.total) for row in rows)

    async def messages(
        self,
        home: Home,
        org_id: UUID,
        *,
        folder_id: UUID | None,
        query: str | None,
        limit: int,
    ) -> tuple[MessageFacts, ...]:
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            folder = (
                await self._folder(session, org_id, folder_id, "inbox")
                if folder_id is not None or not query
                else None
            )
            statement = select(Message).where(Message.org_id == org_id, ~Message.deleted)
            if folder is not None:
                statement = statement.where(Message.folder_id == folder.id)
            if query:
                pattern = f"%{query.replace('%', '\\%').replace('_', '\\_')}%"
                statement = statement.where(
                    or_(
                        Message.subject.ilike(pattern, escape="\\"),
                        Message.from_name.ilike(pattern, escape="\\"),
                        Message.from_address.ilike(pattern, escape="\\"),
                        Message.snippet.ilike(pattern, escape="\\"),
                    )
                )
            rows = list(
                await session.scalars(
                    statement.order_by(Message.sent_at.desc(), Message.id).limit(min(limit, 100))
                )
            )
        return tuple(_summary(row) for row in rows)

    async def message(self, home: Home, org_id: UUID, message_id: UUID) -> MessageDetail:
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            row = await session.scalar(
                select(Message).where(Message.id == message_id, Message.org_id == org_id)
            )
            if row is None:
                raise AppError("message_not_found", HTTPStatus.NOT_FOUND)
            if not row.seen:
                row.seen = True
            attachments = list(
                await session.scalars(
                    select(Attachment)
                    .where(Attachment.message_id == message_id, Attachment.org_id == org_id)
                    .order_by(Attachment.filename)
                )
            )
        return MessageDetail(
            summary=_summary(row),
            body_text=row.body_text,
            body_html=row.body_html,
            attachments=tuple(
                AttachmentFacts(item.id, item.filename, item.content_type, item.size_bytes)
                for item in attachments
            ),
        )

    async def insights(
        self, home: Home, org_id: UUID, folder_id: UUID | None
    ) -> tuple[MailInsightSummary, ...]:
        """Leo's triage of the messages in a folder, most urgent first."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            folder = await self._folder(session, org_id, folder_id, "inbox")
            rows = list(
                await session.scalars(
                    select(Message)
                    .where(
                        Message.org_id == org_id,
                        Message.folder_id == folder.id,
                        ~Message.deleted,
                    )
                    .order_by(Message.sent_at.desc())
                    .limit(50)
                )
            )
        found = [summary_of(row) for row in rows]
        return tuple(
            sorted(
                found,
                key=lambda item: (
                    0 if item.waiting else 1,
                    0 if item.reply_by is None else 1,
                    item.reply_by or item.message_id,
                ),
            )
        )

    async def insight(self, home: Home, org_id: UUID, message_id: UUID) -> MailInsight:
        """Leo's reading of one of the account's messages."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            row = await session.scalar(
                select(Message).where(Message.id == message_id, Message.org_id == org_id)
            )
        if row is None:
            raise AppError("message_not_found", HTTPStatus.NOT_FOUND)
        return insight_of(row)

    async def move(
        self, home: Home, org_id: UUID, message_id: UUID, folder_id: UUID
    ) -> MessageFacts:
        """Move a message to another folder and tell IMAP."""
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            row = await session.scalar(
                select(Message).where(Message.id == message_id, Message.org_id == org_id)
            )
            target = await session.scalar(
                select(Folder).where(Folder.id == folder_id, Folder.org_id == org_id)
            )
            if row is None:
                raise AppError("message_not_found", HTTPStatus.NOT_FOUND)
            if target is None:
                raise AppError("folder_not_found", HTTPStatus.NOT_FOUND)
            source = await session.scalar(select(Folder).where(Folder.id == row.folder_id))
            row.folder_id = folder_id
            row.updated_at = self._clock()
            facts = _summary(row)
            source_name = None if source is None else source.name
        if source_name is not None:
            await self._remote_move(home, org_id, source_name, target.name, row.uid)
        return facts

    async def attachment(
        self, home: Home, org_id: UUID, attachment_id: UUID
    ) -> tuple[str, str, str, str]:
        """The attachment's object key, filename, content type and download address."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            row = await session.scalar(
                select(Attachment).where(
                    Attachment.id == attachment_id, Attachment.org_id == org_id
                )
            )
        if row is None:
            raise AppError("attachment_not_found", HTTPStatus.NOT_FOUND)
        link = await self._objects[home].presign_get(
            row.object_key,
            filename=row.filename,
            disposition=Disposition.ATTACHMENT,
            content_type=row.content_type,
        )
        return link.url, row.filename, row.content_type, row.object_key

    async def set_flags(
        self, home: Home, org_id: UUID, message_id: UUID, change: FlagChange
    ) -> MessageFacts:
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            row = await session.scalar(
                select(Message).where(Message.id == message_id, Message.org_id == org_id)
            )
            if row is None:
                raise AppError("message_not_found", HTTPStatus.NOT_FOUND)
            if change.seen is not None:
                row.seen = change.seen
            if change.starred is not None:
                row.starred = change.starred
            if change.deleted is not None:
                row.deleted = change.deleted
            row.updated_at = self._clock()
            folder = await session.scalar(select(Folder.name).where(Folder.id == row.folder_id))
            uid = row.uid
            facts = _summary(row)
        if folder is not None and change.seen is not None:
            await self._remote_flag(FlagTarget(home, org_id, folder, uid, "\\Seen", change.seen))
        if folder is not None and change.starred is not None:
            await self._remote_flag(
                FlagTarget(home, org_id, folder, uid, "\\Flagged", change.starred)
            )
        return facts

    async def sync(self, home: Home, org_id: UUID) -> SyncResult:
        """Read the server's folders and the messages after each folder's last UID."""
        mailbox = await self._mailbox(home, org_id)
        client = self._client(mailbox)
        remote = await client.folders()
        if not remote:
            remote = (RemoteFolder("INBOX", "inbox"),)
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            stored = {
                row.name: row
                for row in await session.scalars(select(Folder).where(Folder.org_id == org_id))
            }
            for item in remote:
                if item.name not in stored:
                    row = Folder(id=new_id(), org_id=org_id, name=item.name, role=item.role)
                    session.add(row)
                    stored[item.name] = row
            await session.flush()
            folders = {name: (row.id, row.last_uid) for name, row in stored.items()}
        added = 0
        for item in remote:
            folder_id, last_uid = folders[item.name]
            fetched = await client.fetch_new(item.name, last_uid)
            if not fetched:
                continue
            for remote_message in fetched:
                parsed = parse_message(remote_message.raw)
                message_id = new_id()
                message = Message(
                    id=message_id,
                    org_id=org_id,
                    folder_id=folder_id,
                    uid=remote_message.uid,
                    message_id=parsed.message_id,
                    thread_key=parsed.thread_key,
                    subject=parsed.subject,
                    from_name=parsed.from_name,
                    from_address=parsed.from_address,
                    to_addresses=[{"name": a.name, "address": a.address} for a in parsed.to],
                    cc_addresses=[{"name": a.name, "address": a.address} for a in parsed.cc],
                    sent_at=parsed.sent_at,
                    received_at=datetime.now(UTC),
                    size_bytes=remote_message.size,
                    seen="\\Seen" in remote_message.flags,
                    starred="\\Flagged" in remote_message.flags,
                    has_attachments=bool(parsed.attachments),
                    snippet=parsed.snippet,
                    body_text=parsed.body_text,
                    body_html=parsed.body_html,
                )
                async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
                    existing = await session.scalar(
                        select(Message.id).where(
                            Message.folder_id == folder_id, Message.uid == remote_message.uid
                        )
                    )
                    if existing is not None:
                        continue
                    session.add(message)
                    await session.flush()
                    await self._store_attachments(
                        session, home, org_id, message_id, parsed.attachments
                    )
                added += 1
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            for item in remote:
                folder_id = folders[item.name][0]
                await self._refresh_folder(session, org_id, folder_id)
        return SyncResult(len(remote), added)

    async def send(self, home: Home, org_id: UUID, user_id: UUID, request: SendRequest) -> None:
        """Send through SMTP and put the same message into the Sent folder."""
        mailbox = await self._mailbox(home, org_id)
        raw = sent_message(
            OutgoingMessage(
                subject=request.subject,
                sender=mailbox.address,
                to=request.to,
                cc=request.cc,
                text=request.text,
                html=request.html,
            )
        )
        if request.file_ids:
            raw = await self._with_attachments(home, org_id, user_id, raw, request.file_ids)
        settings = self._settings
        password = self._password(mailbox)
        try:
            await aiosmtplib.send(
                raw,
                sender=mailbox.address,
                recipients=[*request.to, *request.cc],
                hostname=settings.timeweb_smtp_host,
                port=settings.timeweb_smtp_port,
                username=mailbox.address,
                password=password,
                use_tls=settings.timeweb_smtp_port == 465,
                start_tls=settings.timeweb_smtp_port != 465,
                timeout=30,
            )
        except (aiosmtplib.SMTPException, OSError) as error:
            raise AppError("smtp_unavailable", HTTPStatus.BAD_GATEWAY) from error
        with suppress(Exception):
            await self._client(mailbox).append_sent(SENT_FOLDER, raw)

    async def _with_attachments(
        self, home: Home, org_id: UUID, user_id: UUID, raw: bytes, file_ids: Sequence[UUID]
    ) -> bytes:
        readers = self._ports.all(FILE_READER)
        if not readers:
            raise AppError("attachments_unavailable", HTTPStatus.CONFLICT)
        message = message_from_bytes(raw, policy=policy.default)
        viewer = Viewer(user_id, account_id=org_id)
        async with self._transactions.begin(
            TenancyScope(home, user_id, org_id), read_only=True
        ) as session:
            facts = await readers[0].facts(session, viewer, list(file_ids))
        total = 0
        for file_id in file_ids[:MAX_ATTACHMENTS]:
            found = facts.get(file_id)
            if found is None:
                raise AppError("file_not_found", HTTPStatus.NOT_FOUND)
            try:
                async with readers[0].open(home, viewer, file_id) as stream:
                    content_type = found.content_type or "application/octet-stream"
                    data = b""
                    async for chunk in stream.chunks(MAX_ATTACHMENT_BYTES):
                        data += chunk
                        if len(data) > MAX_ATTACHMENT_BYTES:
                            raise AppError(
                                "attachment_too_large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE
                            )
            except FileUnreadableError as error:
                raise AppError("file_not_found", HTTPStatus.NOT_FOUND) from error
            total += len(data)
            if total > MAX_ATTACHMENT_BYTES * 2:
                raise AppError("attachments_too_large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            maintype, _, subtype = content_type.partition("/")
            message.add_attachment(
                data,
                maintype=maintype or "application",
                subtype=subtype or "octet-stream",
                filename=found.name,
            )
        return message.as_bytes()

    async def _store_attachments(
        self,
        session: AsyncSession,
        home: Home,
        org_id: UUID,
        message_id: UUID,
        attachments: Sequence[ParsedAttachment],
    ) -> None:
        for item in attachments:
            key = _attachment_key(org_id, message_id, item.id, item.filename)
            await self._objects[home].put(key, item.content, content_type=item.content_type)
            session.add(
                Attachment(
                    id=new_id(),
                    org_id=org_id,
                    message_id=message_id,
                    filename=item.filename,
                    content_type=item.content_type,
                    size_bytes=len(item.content),
                    object_key=key,
                    content_id=item.content_id,
                )
            )

    async def _refresh_folder(self, session: AsyncSession, org_id: UUID, folder_id: UUID) -> None:
        await session.execute(
            update(Folder)
            .where(Folder.id == folder_id)
            .values(
                unread=select(func.count())
                .where(
                    Message.folder_id == folder_id,
                    Message.org_id == org_id,
                    ~Message.seen,
                    ~Message.deleted,
                )
                .scalar_subquery(),
                total=select(func.count())
                .where(Message.folder_id == folder_id, Message.org_id == org_id, ~Message.deleted)
                .scalar_subquery(),
                last_uid=select(func.coalesce(func.max(Message.uid), 0))
                .where(Message.folder_id == folder_id)
                .scalar_subquery(),
                updated_at=datetime.now(UTC),
            )
        )

    async def _folder(
        self, session: AsyncSession, org_id: UUID, folder_id: UUID | None, role: str
    ) -> Folder:
        if folder_id is not None:
            row = await session.scalar(
                select(Folder).where(Folder.id == folder_id, Folder.org_id == org_id)
            )
        else:
            row = await session.scalar(
                select(Folder).where(Folder.org_id == org_id, Folder.role == role)
            )
        if row is None:
            raise AppError("folder_not_found", HTTPStatus.NOT_FOUND)
        return row

    async def _remote_move(
        self, home: Home, org_id: UUID, source: str, target: str, uid: int
    ) -> None:
        with suppress(Exception):
            async with self._transactions.begin(
                TenancyScope(home, org_id=org_id), read_only=True
            ) as session:
                mailbox = await session.scalar(select(Mailbox).where(Mailbox.org_id == org_id))
            if mailbox is not None:
                await self._client(mailbox).move(source, uid, target)

    async def _mailbox(self, home: Home, org_id: UUID) -> Mailbox:
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            row = await session.scalar(select(Mailbox).where(Mailbox.org_id == org_id))
        if row is None or row.status != "ready":
            raise AppError("mailbox_unavailable", HTTPStatus.CONFLICT)
        return row

    def _client(self, mailbox: Mailbox) -> ImapClient:
        return ImapClient(
            mailbox.imap_host, mailbox.imap_port, mailbox.address, self._password(mailbox)
        )

    def _password(self, mailbox: Mailbox) -> str:
        if self._keys is None:
            raise AppError("mailbox_unavailable", HTTPStatus.CONFLICT)
        return self._keys.decrypt(mailbox.password_ciphertext)

    async def _remote_flag(self, target: FlagTarget) -> None:
        with suppress(Exception):
            async with self._transactions.begin(
                TenancyScope(target.home, org_id=target.org_id), read_only=True
            ) as session:
                mailbox = await session.scalar(
                    select(Mailbox).where(Mailbox.org_id == target.org_id)
                )
            if mailbox is None:
                return
            await self._client(mailbox).flags(target.folder, target.uid, target.flag, on=target.on)


def _attachment_key(org_id: UUID, message_id: UUID, attachment_id: str, filename: str) -> str:
    """The bucket key of one attachment, with a filename safe for a URL path."""
    safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in filename)[:100]
    return f"mail/{org_id}/{message_id}/{attachment_id}/{safe}"


def _summary(row: Message) -> MessageFacts:
    return MessageFacts(
        id=row.id,
        folder_id=row.folder_id,
        subject=row.subject,
        from_name=row.from_name,
        from_address=row.from_address,
        to=tuple(
            AddressFacts(item.get("name", ""), item.get("address", ""))
            for item in row.to_addresses or ()
        ),
        cc=tuple(
            AddressFacts(item.get("name", ""), item.get("address", ""))
            for item in row.cc_addresses or ()
        ),
        sent_at=row.sent_at,
        snippet=row.snippet,
        seen=row.seen,
        starred=row.starred,
        has_attachments=row.has_attachments,
    )
