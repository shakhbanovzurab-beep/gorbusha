"""Parsing a fetched RFC 822 message into the fields the mailbox stores."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from email import message_from_bytes, policy
from email.errors import HeaderParseError
from email.message import Message
from email.utils import getaddresses, parsedate_to_datetime
from typing import Final

from gorbusha.core.kernel.ids import new_id
from gorbusha.features.mail.domain.text import cut, html_to_text, snippet_of

BODY_MAX: Final = 2_000_000
ATTACHMENT_MAX: Final = 25_000_000
SUBJECT_MAX: Final = 1_000
SNIPPET_MAX: Final = 240
# «Re:» и «Fwd:» — соглашение RFC 5322 §3.6.5, а не слово языка: клиенты пишут их на всех языках.
REPLY_PREFIX: Final = re.compile(r"^\s*((re|fwd?)\s*(\[\d+\])?\s*:\s*)+", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class ParsedAddress:
    name: str
    address: str


@dataclass(frozen=True, slots=True)
class ParsedAttachment:
    id: str
    filename: str
    content_type: str
    content: bytes
    content_id: str | None


@dataclass(frozen=True, slots=True)
class ParsedMessage:
    message_id: str | None
    in_reply_to: str | None
    reference_ids: str | None
    thread_key: str
    subject: str
    from_name: str
    from_address: str
    to: tuple[ParsedAddress, ...]
    cc: tuple[ParsedAddress, ...]
    sent_at: datetime
    snippet: str
    body_text: str
    body_html: str | None
    bulk: bool
    attachments: tuple[ParsedAttachment, ...]


def parse_message(raw: bytes) -> ParsedMessage:
    """The message's headers, bodies and attachments; never raises on malformed MIME."""
    message = message_from_bytes(raw, policy=policy.default)
    subject = cut(_header(message, "Subject"), SUBJECT_MAX)
    sender = _addresses(message, "From")
    first = sender[0] if sender else ParsedAddress("", "unknown@invalid")
    body_text, body_html, attachments = _parts(message)
    if not body_text.strip() and body_html:
        body_text = html_to_text(body_html)
    message_id = _clean_id(_header(message, "Message-ID"))
    references = " ".join(_ids(_header(message, "References"))) or None
    in_reply_to = next(iter(_ids(_header(message, "In-Reply-To"))), None)
    return ParsedMessage(
        message_id=message_id,
        in_reply_to=in_reply_to,
        reference_ids=references,
        thread_key=thread_key_of(references, in_reply_to, message_id, subject),
        subject=subject,
        from_name=first.name,
        from_address=first.address[:254],
        to=tuple(_addresses(message, "To")),
        cc=tuple(_addresses(message, "Cc")),
        sent_at=_date(_header(message, "Date")),
        snippet=snippet_of(body_text, SNIPPET_MAX),
        body_text=body_text[:BODY_MAX],
        body_html=body_html[:BODY_MAX] if body_html is not None else None,
        bulk=_bulk(message),
        attachments=attachments,
    )


CID_REFERENCE: Final = re.compile(r"""cid:([^"'\s>)]+)""", re.IGNORECASE)


def referenced_cids(markup: str | None) -> frozenset[str]:
    """The Content-IDs an HTML body shows as pictures."""
    return frozenset(match.group(1).strip("<>") for match in CID_REFERENCE.finditer(markup or ""))


def has_files(parsed: ParsedMessage) -> bool:
    """Whether the message carries a file beyond the pictures its HTML shows."""
    shown = referenced_cids(parsed.body_html)
    return any(
        item.content_id is None or item.content_id not in shown for item in parsed.attachments
    )


def thread_key_of(
    references: str | None, in_reply_to: str | None, message_id: str | None, subject: str
) -> str:
    """The conversation a message belongs to: the first id of its references, else the
    message it answers, else its own id; a message without ids joins by its subject."""
    for candidate in ((references or "").split()[:1], [in_reply_to], [message_id]):
        if candidate and candidate[0]:
            return candidate[0]
    return f"subject:{base_subject(subject).casefold()}"


def base_subject(subject: str) -> str:
    """The subject without its `Re:` and `Fwd:` prefixes."""
    return REPLY_PREFIX.sub("", subject).strip()


def _parts(message: Message) -> tuple[str, str | None, tuple[ParsedAttachment, ...]]:
    text: list[str] = []
    html: list[str] = []
    attachments: list[ParsedAttachment] = []
    for part in message.walk():
        if part.is_multipart():
            continue
        content_type = part.get_content_type()
        disposition = part.get_content_disposition()
        filename = _filename(part)
        content_id = _clean_id(_header(part, "Content-ID"))
        body_part = content_type in {"text/plain", "text/html"} and not filename
        if disposition == "attachment" or not body_part:
            content = _payload(part)
            if content is not None and len(content) <= ATTACHMENT_MAX:
                attachments.append(
                    ParsedAttachment(
                        id=new_id().hex,
                        filename=cut(filename or _default_name(content_type), 255),
                        content_type=content_type[:200],
                        content=content,
                        content_id=content_id,
                    )
                )
            continue
        decoded = _text(part)
        if not decoded:
            continue
        (html if content_type == "text/html" else text).append(decoded)
    return "\n".join(text), ("\n".join(html) or None), tuple(attachments)


def _default_name(content_type: str) -> str:
    maintype, _, subtype = content_type.partition("/")
    return f"{maintype or 'file'}.{subtype or 'bin'}" if maintype == "image" else "attachment"


def _filename(part: Message) -> str | None:
    try:
        name = part.get_filename()
    except HeaderParseError, ValueError, LookupError:
        return None
    return " ".join(name.split()) if name else None


def _payload(part: Message) -> bytes | None:
    try:
        value = part.get_payload(decode=True)
    except ValueError, LookupError:
        return None
    return value if isinstance(value, bytes) else None


def _text(part: Message) -> str:
    payload = _payload(part)
    if payload is None:
        return ""
    charset = part.get_content_charset() or "utf-8"
    try:
        return payload.decode(charset, errors="replace")
    except LookupError:
        return payload.decode("utf-8", errors="replace")


def _header(message: Message, name: str) -> str:
    try:
        value = message.get(name)
    except HeaderParseError, ValueError, LookupError, IndexError:
        return ""
    return "" if value is None else str(value).replace("\r", " ").replace("\n", " ").strip()


def _addresses(message: Message, name: str) -> list[ParsedAddress]:
    try:
        values = message.get_all(name, [])
    except HeaderParseError, ValueError, LookupError, IndexError:
        return []
    found: list[ParsedAddress] = []
    for display, address in getaddresses([str(value) for value in values if value]):
        if address and "@" in address:
            found.append(ParsedAddress(cut(display.strip(), 200), address.strip()))
    return found


def _bulk(message: Message) -> bool:
    precedence = _header(message, "Precedence").lower()
    return bool(
        _header(message, "List-Unsubscribe")
        or _header(message, "List-Id")
        or precedence in {"bulk", "list", "junk"}
        or _header(message, "Auto-Submitted").lower().startswith("auto-")
    )


def _ids(value: str) -> list[str]:
    return [cleaned for item in re.findall(r"<[^>]+>|\S+", value) if (cleaned := _clean_id(item))]


def _clean_id(value: str) -> str | None:
    text = value.strip().strip("<>").strip()
    return text[:500] or None


def _date(value: str) -> datetime:
    if value:
        try:
            parsed = parsedate_to_datetime(value)
        except TypeError, ValueError, IndexError:
            return datetime.now(UTC)
        return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=UTC)
    return datetime.now(UTC)
