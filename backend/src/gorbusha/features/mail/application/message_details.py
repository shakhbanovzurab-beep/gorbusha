"""Message details in batch: facts, attachments and safe inline pictures."""

import asyncio
from collections import defaultdict
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from urllib.parse import urlsplit
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.storage.port import Disposition, ObjectStorage
from gorbusha.features.mail.application.facts import (
    AddressFacts,
    AttachmentFacts,
    MessageDetail,
    MessageFacts,
)
from gorbusha.features.mail.application.queries import thread_counts
from gorbusha.features.mail.domain.html import sanitize
from gorbusha.features.mail.domain.parsing import referenced_cids
from gorbusha.features.mail.infrastructure.client_records import MessageLabel
from gorbusha.features.mail.infrastructure.message_records import Attachment, Message
from gorbusha.features.mail.infrastructure.reading_records import Reading


@dataclass(frozen=True, slots=True)
class _View:
    """Everything one message detail is built from, after the shared reads."""

    row: Message
    role: str
    summary: MessageFacts
    files: tuple[Attachment, ...]
    shown: Collection[str]
    links: dict[str, str]


async def details(
    session: AsyncSession,
    org_id: UUID,
    objects: ObjectStorage,
    pairs: Sequence[tuple[Message, str]],
) -> tuple[MessageDetail, ...]:
    """The messages of a thread or one message, ready to show, with shared reads."""
    if not pairs:
        return ()
    rows = [row for row, _role in pairs]
    facts = await facts_many(session, org_id, rows, threads=False)
    files = await _attachments(session, org_id, rows)
    shown = {row.id: referenced_cids(row.body_html) for row in rows}
    inline = [
        (index, item)
        for index, row in enumerate(rows)
        for item in files.get(row.id, ())
        if item.content_id and item.content_id in shown[row.id]
    ]
    links = await asyncio.gather(
        *(
            objects.presign_get(
                item.object_key,
                filename=item.filename,
                disposition=Disposition.INLINE,
                content_type=item.content_type,
            )
            for _index, item in inline
        )
    )
    urls: dict[int, dict[str, str]] = defaultdict(dict)
    for (index, item), link in zip(inline, links, strict=True):
        urls[index][item.content_id or ""] = link.url
    return tuple(
        _detail(
            _View(
                row,
                role,
                facts[index],
                files.get(row.id, ()),
                shown[row.id],
                urls[index],
            )
        )
        for index, (row, role) in enumerate(pairs)
    )


async def facts_many(
    session: AsyncSession,
    org_id: UUID,
    rows: Sequence[Message],
    *,
    threads: bool,
) -> tuple[MessageFacts, ...]:
    """List facts for many messages with labels, readings and conversation counts."""
    ids = [row.id for row in rows]
    if not ids:
        return ()
    labels: dict[UUID, list[UUID]] = {}
    for message_id, label_id in await session.execute(
        select(MessageLabel.message_id, MessageLabel.label_id).where(
            MessageLabel.message_id.in_(ids)
        )
    ):
        labels.setdefault(message_id, []).append(label_id)
    readings = {
        reading.message_id: reading
        for reading in await session.scalars(select(Reading).where(Reading.message_id.in_(ids)))
    }
    sizes: dict[str, tuple[int, int]] = {}
    if threads:
        keys = list({row.thread_key for row in rows})
        for key, total, unread in await session.execute(thread_counts(org_id, keys)):
            sizes[key] = (total, unread)
    return tuple(
        facts_of(row, labels.get(row.id, ()), readings.get(row.id), sizes.get(row.thread_key))
        for row in rows
    )


async def _attachments(
    session: AsyncSession, org_id: UUID, rows: Sequence[Message]
) -> dict[UUID, tuple[Attachment, ...]]:
    found: dict[UUID, list[Attachment]] = defaultdict(list)
    items = await session.scalars(
        select(Attachment)
        .where(
            Attachment.org_id == org_id,
            Attachment.message_id.in_([row.id for row in rows]),
        )
        .order_by(Attachment.filename)
    )
    for item in items:
        found[item.message_id].append(item)
    return {message_id: tuple(values) for message_id, values in found.items()}


def _detail(view: _View) -> MessageDetail:
    safe = sanitize(view.row.body_html, view.links) if view.row.body_html else None
    origins = {origin for url in view.links.values() if (origin := _origin(url)) is not None}
    return MessageDetail(
        summary=view.summary,
        folder_role=view.role,
        body_text=view.row.body_text,
        html=None if safe is None else safe.html,
        remote_images=0 if safe is None else safe.remote_images,
        attachments=tuple(
            AttachmentFacts(
                item.id,
                item.filename,
                item.content_type,
                item.size_bytes,
                inline=bool(item.content_id and item.content_id in view.shown),
            )
            for item in view.files
        ),
        message_id=view.row.message_id,
        reference_ids=view.row.reference_ids,
        inline_origins=tuple(sorted(origins)),
    )


def _origin(url: str) -> str | None:
    """The scheme and authority of a generated link, or None for a non-HTTP one."""
    parts = urlsplit(url)
    if parts.scheme not in {"http", "https"} or not parts.netloc:
        return None
    return f"{parts.scheme}://{parts.netloc}"


def facts_of(
    row: Message,
    labels: Sequence[UUID],
    reading: Reading | None,
    size: tuple[int, int] | None,
) -> MessageFacts:
    """A message's list facts with its labels, Leo's verdict and its conversation's size."""
    triage = None
    if reading is not None and reading.status == "ready":
        triage = reading.user_triage or reading.triage
    total, unread = size or (1, 0 if row.seen else 1)
    return MessageFacts(
        id=row.id,
        folder_id=row.folder_id,
        thread_key=row.thread_key,
        subject=row.subject,
        from_name=row.from_name,
        from_address=row.from_address,
        to=tuple(
            AddressFacts(a.get("name", ""), a.get("address", "")) for a in row.to_addresses or ()
        ),
        cc=tuple(
            AddressFacts(a.get("name", ""), a.get("address", "")) for a in row.cc_addresses or ()
        ),
        sent_at=row.sent_at,
        snippet=row.snippet,
        seen=row.seen,
        starred=row.starred,
        answered=row.answered,
        has_attachments=row.has_attachments,
        labels=tuple(labels),
        thread_size=total,
        thread_unread=unread,
        triage=triage,
        urgency=None if reading is None else reading.urgency,
    )
