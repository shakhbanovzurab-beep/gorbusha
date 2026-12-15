"""Sending a draft over SMTP, with its copy in Sent and the source marked answered (ADR 0100).

One send per draft at a time (a lock); the draft is deleted only after SMTP took the message.
A refused SMTP login repairs the mailbox's password once, as IMAP does. The Sent copy and the
`\\Answered` flag are best kept but not worth a second message: their failure is logged and
the next sync shows the server's state.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from http import HTTPStatus
from typing import Final
from uuid import UUID

import aiosmtplib
import structlog
from sqlalchemy import select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.kv.locks import DistributedLocks, LockOutagePolicy
from gorbusha.core.storage.port import ObjectStorage
from gorbusha.features.mail.application.drafts import FILES_MAX_BYTES, MailDrafts
from gorbusha.features.mail.application.mailbox_access import MailboxGate, MailboxKey
from gorbusha.features.mail.domain.outgoing import (
    OutgoingFile,
    OutgoingMessage,
    compose,
    message_id_for,
)
from gorbusha.features.mail.infrastructure.client_records import DraftAttachment
from gorbusha.features.mail.infrastructure.imap import ImapSession
from gorbusha.features.mail.infrastructure.message_records import Folder, Message

SEND_LOCK: Final = timedelta(minutes=2)
SMTP_TIMEOUT: Final = 60
log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class Envelope:
    """The headers and the reply context of a message about to leave."""

    to: tuple[str, ...]
    cc: tuple[str, ...]
    bcc: tuple[str, ...]
    subject: str
    html: str
    text: str
    source_message_id: UUID | None


@dataclass(frozen=True, slots=True)
class Sent:
    message_id: str


class MailSending:
    """Sends the account's mail."""

    def __init__(
        self,
        transactions: Transactions,
        gate: MailboxGate,
        drafts: MailDrafts,
        objects: ObjectStorage,
        locks: DistributedLocks,
    ) -> None:
        self._transactions = transactions
        self._gate = gate
        self._drafts = drafts
        self._objects = objects
        self._locks = locks

    async def send_draft(
        self, org_id: UUID, user_id: UUID, draft_id: UUID, sender_name: str
    ) -> Sent:
        """Send a draft once and delete it."""
        async with self._locks.hold(
            f"mail.send.{draft_id}", ttl=SEND_LOCK, outage=LockOutagePolicy.FAIL_CLOSED
        ) as lease:
            if lease is None:
                raise AppError("draft_sending", HTTPStatus.CONFLICT)
            draft = await self._drafts.get(org_id, user_id, draft_id)
            content = draft.content
            envelope = Envelope(
                content.to,
                content.cc,
                content.bcc,
                content.subject,
                content.html,
                content.text,
                content.source_message_id,
            )
            files = await self._files(org_id, [item.id for item in draft.files])
            sent = await self.send(org_id, envelope, files, sender_name)
            await self._drafts.delete(org_id, user_id, draft_id)
        return sent

    async def send(
        self, org_id: UUID, envelope: Envelope, files: Sequence[OutgoingFile], sender_name: str
    ) -> Sent:
        """Hand the message to SMTP, keep its copy in Sent, mark its source answered."""
        _check(envelope, files)
        key = await self._gate.key(org_id)
        source = await self._source(org_id, envelope.source_message_id)
        message_id = message_id_for(key.address)
        outgoing = OutgoingMessage(
            sender=key.address,
            sender_name=sender_name,
            to=envelope.to,
            cc=envelope.cc,
            subject=envelope.subject,
            html=envelope.html,
            text=envelope.text,
            in_reply_to=None if source is None else source.message_id,
            references=_references(source),
        )
        raw = compose(outgoing, list(files), message_id)
        await self._deliver(key, raw, [*envelope.to, *envelope.cc, *envelope.bcc])
        await self._after(org_id, raw, source)
        return Sent(message_id)

    async def _deliver(self, key: MailboxKey, raw: bytes, recipients: list[str]) -> None:
        """SMTP; a refused login repairs the password once, a second refusal fails the box."""
        try:
            await _smtp(key, raw, recipients)
        except aiosmtplib.SMTPAuthenticationError:
            repaired = await self._gate.repair(key)
            try:
                await _smtp(repaired, raw, recipients)
            except aiosmtplib.SMTPAuthenticationError as error:
                await self._gate.fail(key.org_id, "mailbox_auth_failed")
                raise AppError("mailbox_auth_failed", HTTPStatus.CONFLICT) from error

    async def _after(self, org_id: UUID, raw: bytes, source: Message | None) -> None:
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            sent = await session.scalar(
                select(Folder.remote_name).where(Folder.org_id == org_id, Folder.role == "sent")
            )
            origin = None
            if source is not None:
                origin = await session.scalar(
                    select(Folder.remote_name).where(Folder.id == source.folder_id)
                )
        source_uid = None if source is None else source.uid

        def work(session: ImapSession) -> None:
            if sent is not None:
                session.append(sent, raw, "(\\Seen)")
            if origin is not None and source_uid is not None:
                session.select(origin, readonly=False)
                session.store(source_uid, "\\Answered", on=True)

        try:
            await self._gate.imap(org_id, lambda client: client.run(work))
        except AppError as error:
            log.warning(
                "Копия отправленного письма не сохранена", org_id=str(org_id), code=error.code
            )
            return
        if source is not None:
            async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
                row = await session.get(Message, source.id)
                if row is not None:
                    row.answered = True

    async def _source(self, org_id: UUID, message_id: UUID | None) -> Message | None:
        if message_id is None:
            return None
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            return await session.scalar(
                select(Message).where(Message.id == message_id, Message.org_id == org_id)
            )

    async def _files(self, org_id: UUID, ids: Sequence[UUID]) -> list[OutgoingFile]:
        if not ids:
            return []
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            rows = list(
                await session.scalars(
                    select(DraftAttachment).where(DraftAttachment.id.in_(list(ids)))
                )
            )
        found: list[OutgoingFile] = []
        total = 0
        for row in rows:
            total += row.size_bytes
            if total > FILES_MAX_BYTES:
                raise AppError("attachments_too_large", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            async with self._objects.open(row.object_key) as stream:
                content = b"".join([chunk async for chunk in stream.chunks(1024 * 1024)])
            found.append(
                OutgoingFile(str(row.id), row.filename, row.content_type, content, row.inline)
            )
        return found


def _check(envelope: Envelope, files: Sequence[OutgoingFile]) -> None:
    """A message has someone to go to and something to carry."""
    if not (envelope.to or envelope.cc or envelope.bcc):
        raise AppError("recipients_required", HTTPStatus.UNPROCESSABLE_CONTENT)
    if not (envelope.html.strip() or envelope.text.strip() or files or envelope.subject.strip()):
        raise AppError("message_empty", HTTPStatus.UNPROCESSABLE_CONTENT)


def _references(source: Message | None) -> str | None:
    """The References of a reply: the source's own chain and the source itself."""
    if source is None:
        return None
    return (
        " ".join(item for item in (source.reference_ids or "", source.message_id or "") if item)
        or None
    )


async def _smtp(key: MailboxKey, raw: bytes, recipients: list[str]) -> None:
    implicit = key.smtp_port == 465
    try:
        await aiosmtplib.send(
            raw,
            sender=key.address,
            recipients=recipients,
            hostname=key.smtp_host,
            port=key.smtp_port,
            username=key.address,
            password=key.password,
            use_tls=implicit,
            start_tls=not implicit,
            timeout=SMTP_TIMEOUT,
        )
    except aiosmtplib.SMTPAuthenticationError:
        raise
    except aiosmtplib.SMTPRecipientsRefused as error:
        raise AppError("recipients_refused", HTTPStatus.UNPROCESSABLE_CONTENT) from error
    except aiosmtplib.SMTPResponseException as error:
        log.warning("SMTP отклонил письмо", code=error.code)
        raise AppError("smtp_refused", HTTPStatus.BAD_GATEWAY) from error
    except (aiosmtplib.SMTPException, OSError) as error:
        raise AppError("smtp_unavailable", HTTPStatus.BAD_GATEWAY) from error
