"""The MIME message a person sends: HTML with its text twin, inline pictures and files."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import format_datetime, formataddr, make_msgid
from typing import Final

from gorbusha.features.mail.domain.text import html_to_text

# Картинка редактора несёт id вложения черновика; в письме она становится частью cid:.
INLINE_IMAGE: Final = re.compile(
    r"""<img\b([^>]*?)\bdata-mail-attachment=["']([0-9a-f-]{36})["']([^>]*)>""", re.IGNORECASE
)
SRC: Final = re.compile(r"""\ssrc=["'][^"']*["']""", re.IGNORECASE)
BODY_STYLE: Final = (
    "font-family:-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif,"
    "'Apple Color Emoji','Segoe UI Emoji','Noto Color Emoji';font-size:14px;line-height:1.5"
)


@dataclass(frozen=True, slots=True)
class OutgoingFile:
    """A file that travels with the message; `inline` files are pictures in its text."""

    id: str
    filename: str
    content_type: str
    content: bytes
    inline: bool


@dataclass(frozen=True, slots=True)
class OutgoingMessage:
    """What a person sends."""

    sender: str
    sender_name: str
    to: tuple[str, ...]
    cc: tuple[str, ...]
    subject: str
    html: str
    text: str
    in_reply_to: str | None = None
    references: str | None = None


def message_id_for(sender: str) -> str:
    """A new Message-ID on the sender's domain, without angle brackets."""
    domain = sender.rpartition("@")[2] or "localhost"
    return make_msgid(domain=domain).strip("<>")


def inline_ids(html: str) -> set[str]:
    """The draft files the HTML shows as pictures."""
    return {match.group(2) for match in INLINE_IMAGE.finditer(html)}


def compose(outgoing: OutgoingMessage, files: list[OutgoingFile], message_id: str) -> bytes:
    """The message as bytes for SMTP and for the Sent folder (Bcc never appears in it)."""
    message = _headed(outgoing, message_id)
    html = _with_cids(outgoing.html)
    message.set_content(outgoing.text.strip() or html_to_text(html))
    shown = inline_ids(outgoing.html)
    if html.strip():
        message.add_alternative(_document(html), subtype="html")
        _add_pictures(message, [item for item in files if item.inline and item.id in shown])
    for item in files:
        if not (item.inline and item.id in shown):
            maintype, _, subtype = item.content_type.partition("/")
            message.add_attachment(
                item.content,
                maintype=maintype or "application",
                subtype=subtype or "octet-stream",
                filename=item.filename,
            )
    return message.as_bytes()


def _headed(outgoing: OutgoingMessage, message_id: str) -> EmailMessage:
    """A message with its addresses, date, id and the conversation it continues."""
    message = EmailMessage()
    message["Subject"] = outgoing.subject
    message["From"] = formataddr((outgoing.sender_name, outgoing.sender))
    message["To"] = ", ".join(outgoing.to)
    if outgoing.cc:
        message["Cc"] = ", ".join(outgoing.cc)
    message["Date"] = format_datetime(datetime.now(UTC))
    message["Message-ID"] = f"<{message_id}>"
    if outgoing.in_reply_to:
        message["In-Reply-To"] = f"<{outgoing.in_reply_to}>"
    if outgoing.references:
        message["References"] = " ".join(f"<{item}>" for item in outgoing.references.split())
    return message


def _add_pictures(message: EmailMessage, pictures: list[OutgoingFile]) -> None:
    """The pictures the HTML shows, as related parts with their Content-ID."""
    html_part = message.get_body(preferencelist=("html",))
    if html_part is None:
        return
    for item in pictures:
        maintype, _, subtype = item.content_type.partition("/")
        html_part.add_related(
            item.content,
            maintype=maintype,
            subtype=subtype,
            cid=f"<{item.id}>",
            filename=item.filename,
            disposition="inline",
        )


def _with_cids(html: str) -> str:
    def swap(match: re.Match[str]) -> str:
        before, attachment, after = match.group(1), match.group(2), match.group(3)
        rest = SRC.sub("", f"{before} {after}").strip()
        return f'<img src="cid:{attachment}" {rest}>'.replace("  ", " ")

    return INLINE_IMAGE.sub(swap, html)


def _document(html: str) -> str:
    return (
        '<!DOCTYPE html><html><head><meta charset="utf-8"></head>'
        f'<body><div style="{BODY_STYLE}">{html}</div></body></html>'
    )
