"""The SQL of a list or a search: one view, any filters, keyset pages, conversations."""

import base64
from datetime import datetime
from http import HTTPStatus
from typing import Final
from uuid import UUID

from sqlalchemy import ColumnElement, Select, and_, cast, exists, func, or_, select, true
from sqlalchemy.dialects.postgresql import TEXT, distinct_on

from gorbusha.core.db.search import fields_condition
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.search import search_terms, search_variants
from gorbusha.features.mail.application.facts import MailView, SearchFilter
from gorbusha.features.mail.infrastructure.client_records import MessageLabel
from gorbusha.features.mail.infrastructure.message_records import Folder, Message

# Виды по роли папки; «Все письма» и фильтры обходят всё, кроме спама и корзины.
ROLE_VIEWS: Final = {
    MailView.INBOX: "inbox",
    MailView.SENT: "sent",
    MailView.ARCHIVE: "archive",
    MailView.SPAM: "spam",
    MailView.TRASH: "trash",
}
HIDDEN_ROLES: Final = ("spam", "trash")


def escaped(value: str) -> str:
    """A LIKE pattern that matches the value anywhere, literally."""
    return "%" + value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def conditions(org_id: UUID, wanted: SearchFilter) -> list[ColumnElement[bool]]:
    """The WHERE of a filter, with the folder join done by the caller."""
    where: list[ColumnElement[bool]] = [Message.org_id == org_id, ~Message.deleted]
    where.append(_place(wanted))
    if wanted.view is MailView.IMPORTANT or wanted.important:
        where.append(Message.starred.is_(True))
    if wanted.view is MailView.UNREAD or wanted.unread:
        where.append(~Message.seen)
    if wanted.view is MailView.ATTACHMENTS or wanted.has_attachments:
        where.append(Message.has_attachments.is_(True))
    label = wanted.label_id
    if wanted.view is MailView.LABEL and label is None:
        raise AppError("label_required", HTTPStatus.UNPROCESSABLE_CONTENT)
    if label is not None:
        where.append(
            exists().where(MessageLabel.message_id == Message.id, MessageLabel.label_id == label)
        )
    where.extend(_text_conditions(wanted))
    if wanted.after is not None:
        where.append(Message.sent_at >= wanted.after)
    if wanted.before is not None:
        where.append(Message.sent_at < wanted.before)
    return where


def _place(wanted: SearchFilter) -> ColumnElement[bool]:
    """The folders a view looks in."""
    role = ROLE_VIEWS.get(wanted.view)
    if role is not None:
        return Folder.role == role
    if wanted.view is MailView.FOLDER:
        if wanted.folder_id is None:
            raise AppError("folder_required", HTTPStatus.UNPROCESSABLE_CONTENT)
        return Message.folder_id == wanted.folder_id
    return Folder.role.not_in(HIDDEN_ROLES)


def _expanded_tsquery(words: str) -> ColumnElement[bool] | None:
    groups: list[str] = []
    for term in search_terms(words):
        variants: list[str] = []
        for variant in search_variants(term):
            if not variant.isalnum():
                continue
            variants.append(variant)
            if "е" in variant:
                variants.append(variant.replace("е", "ё", 1))
                variants.append(variant.replace("е", "ё"))
        unique = list(dict.fromkeys(variants))
        if unique:
            groups.append("(" + " | ".join(unique) + ")")
    if not groups:
        return None
    return Message.search.op("@@")(func.to_tsquery("simple", " & ".join(groups)))


def _text_conditions(wanted: SearchFilter) -> list[ColumnElement[bool]]:
    where: list[ColumnElement[bool]] = []
    if wanted.query:
        words = " ".join(wanted.query.split())
        tsquery = func.websearch_to_tsquery("simple", words)
        expanded = _expanded_tsquery(words)
        headers = fields_condition(
            [Message.subject, Message.from_name, Message.from_address], words
        )
        found: list[ColumnElement[bool]] = [Message.search.op("@@")(tsquery), headers]
        if expanded is not None:
            found.append(expanded)
        where.append(or_(*found))
    if wanted.sender:
        pattern = escaped(wanted.sender.strip())
        where.append(
            or_(
                Message.from_name.ilike(pattern, escape="\\"),
                Message.from_address.ilike(pattern, escape="\\"),
            )
        )
    if wanted.recipient:
        pattern = escaped(wanted.recipient.strip())
        where.append(
            or_(
                cast(Message.to_addresses, TEXT).ilike(pattern, escape="\\"),
                cast(Message.cc_addresses, TEXT).ilike(pattern, escape="\\"),
            )
        )
    if wanted.subject:
        where.append(Message.subject.ilike(escaped(wanted.subject.strip()), escape="\\"))
    return where


def listing(org_id: UUID, wanted: SearchFilter) -> Select[Message]:
    """Messages of the filter; with `threads`, only the newest message of each conversation."""
    where = conditions(org_id, wanted)
    if not wanted.threads:
        return select(Message).join(Folder, Folder.id == Message.folder_id).where(*where)
    newest = (
        select(Message.id)
        .join(Folder, Folder.id == Message.folder_id)
        .where(*where)
        .ext(distinct_on(Message.thread_key))
        .order_by(Message.thread_key, Message.sent_at.desc(), Message.id.desc())
        .subquery()
    )
    return select(Message).where(Message.id.in_(select(newest.c.id)))


def page_of(statement: Select[Message], cursor: str | None, limit: int) -> Select[Message]:
    """One page, newest first, after the cursor."""
    if cursor:
        moment, message_id = decode_cursor(cursor)
        statement = statement.where(
            or_(
                Message.sent_at < moment,
                and_(Message.sent_at == moment, Message.id < message_id),
            )
        )
    return statement.order_by(Message.sent_at.desc(), Message.id.desc()).limit(limit + 1)


def thread_counts(org_id: UUID, keys: list[str]) -> Select[str, int, int]:
    """Messages and unread messages per conversation, outside spam and the trash."""
    return (
        select(
            Message.thread_key,
            func.count(),
            func.count().filter(~Message.seen),
        )
        .join(Folder, Folder.id == Message.folder_id)
        .where(
            Message.org_id == org_id,
            Message.thread_key.in_(keys) if keys else true(),
            ~Message.deleted,
            Folder.role.not_in(HIDDEN_ROLES),
        )
        .group_by(Message.thread_key)
    )


def encode_cursor(moment: datetime, message_id: UUID) -> str:
    return base64.urlsafe_b64encode(f"{moment.isoformat()}|{message_id}".encode()).decode()


def decode_cursor(cursor: str) -> tuple[datetime, UUID]:
    try:
        moment, _, message_id = base64.urlsafe_b64decode(cursor.encode()).decode().partition("|")
        return datetime.fromisoformat(moment), UUID(message_id)
    except (ValueError, UnicodeDecodeError) as error:
        raise AppError("cursor_invalid", HTTPStatus.UNPROCESSABLE_CONTENT) from error
