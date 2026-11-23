"""Parsing a fetched RFC 822 message into the fields the mailbox stores."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from email import message_from_bytes, policy
from email.message import EmailMessage, Message
from email.utils import format_datetime, getaddresses, parsedate_to_datetime
from typing import Final

from gorbusha.core.kernel.ids import new_id

BODY_MAX: Final = 2_000_000
ATTACHMENT_MAX: Final = 25_000_000
SUBJECT_MAX: Final = 1_000
SNIPPET_MAX: Final = 240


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
class OutgoingMessage:
    """What a person sends: the headers, the two bodies and the sender's address."""

    subject: str
    sender: str
    to: tuple[str, ...]
    cc: tuple[str, ...]
    text: str
    html: str | None


@dataclass(frozen=True, slots=True)
class ParsedMessage:
    message_id: str | None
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
    attachments: tuple[ParsedAttachment, ...]


def parse_message(raw: bytes) -> ParsedMessage:
    """The message's headers, bodies and attachments; never raises on malformed MIME."""
    message = message_from_bytes(raw, policy=policy.default)
    subject = _header(message.get("Subject"))[:SUBJECT_MAX]
    sender = _addresses(message.get_all("From", []))
    first = sender[0] if sender else ParsedAddress("", "unknown@invalid")
    from_name, from_address = first.name, first.address
    to = _addresses(message.get_all("To", []))
    cc = _addresses(message.get_all("Cc", []))
    body_text, body_html, attachments = _parts(message)
    sent_at = _date(message.get("Date"))
    message_id = _clean_id(message.get("Message-ID"))
    thread_key = _thread_key(message, subject)
    snippet = " ".join(body_text.split())[:SNIPPET_MAX]
    return ParsedMessage(
        message_id=message_id,
        thread_key=thread_key,
        subject=subject,
        from_name=from_name,
        from_address=from_address,
        to=tuple(to),
        cc=tuple(cc),
        sent_at=sent_at,
        snippet=snippet,
        body_text=body_text[:BODY_MAX],
        body_html=body_html[:BODY_MAX] if body_html is not None else None,
        attachments=attachments,
    )


def sent_message(outgoing: OutgoingMessage) -> bytes:
    """A MIME message for SMTP; attachments are added by the sender."""
    message = EmailMessage()
    message["Subject"] = outgoing.subject
    message["From"] = outgoing.sender
    message["To"] = ", ".join(outgoing.to)
    if outgoing.cc:
        message["Cc"] = ", ".join(outgoing.cc)
    message["Date"] = _now_header()
    message.set_content(outgoing.text)
    if outgoing.html:
        message.add_alternative(outgoing.html, subtype="html")
    return message.as_bytes()


def _parts(message: Message) -> tuple[str, str | None, tuple[ParsedAttachment, ...]]:
    text: list[str] = []
    html: list[str] = []
    attachments: list[ParsedAttachment] = []
    for part in message.walk():
        if part.is_multipart():
            continue
        content_type = part.get_content_type()
        disposition = part.get_content_disposition()
        filename = part.get_filename()
        if disposition == "attachment" or (filename and disposition != "inline"):
            content = _payload(part)
            if content is not None and len(content) <= ATTACHMENT_MAX:
                attachments.append(
                    ParsedAttachment(
                        id=new_id().hex,
                        filename=(filename or "attachment")[:255],
                        content_type=content_type,
                        content=content,
                        content_id=_clean_id(part.get("Content-ID")),
                    )
                )
            continue
        if content_type == "text/plain":
            decoded = _text(part)
            if decoded:
                text.append(decoded)
        elif content_type == "text/html":
            decoded = _text(part)
            if decoded:
                html.append(decoded)
    return "\n".join(text), ("\n".join(html) or None), tuple(attachments)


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


def _addresses(values: object) -> list[ParsedAddress]:
    if not isinstance(values, list):
        values = [values]
    found: list[ParsedAddress] = []
    for name, address in getaddresses([str(value) for value in values if value]):
        if address:
            found.append(ParsedAddress(_header(name), address.strip()))
    return found


def _header(value: object) -> str:
    return "" if value is None else str(value).replace("\r", " ").replace("\n", " ").strip()


def _clean_id(value: object) -> str | None:
    text = _header(value).strip().strip("<>")
    return text or None


def _thread_key(message: Message, subject: str) -> str:
    for header in ("References", "In-Reply-To", "Message-ID"):
        value = message.get(header)
        if value:
            first = _clean_id(str(value).split()[0])
            if first:
                return first
    base = re.sub(r"^(re|fwd?|aw|sv):\s*", "", subject, flags=re.IGNORECASE).strip()
    return f"subject:{base.casefold()}" if base else "subject:"


def _date(value: object) -> datetime:
    if value:
        try:
            parsed = parsedate_to_datetime(str(value))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=UTC)
            return parsed
        except TypeError, ValueError, IndexError:
            pass
    return datetime.now(UTC)


def _now_header() -> str:
    return format_datetime(datetime.now(UTC))
