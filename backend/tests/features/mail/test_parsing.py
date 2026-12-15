"""The MIME parser, the outgoing message and the IMAP replies (G8.12, ADR 0100)."""

import imaplib
from email import message_from_bytes, policy
from email.message import EmailMessage
from typing import Any, cast

from gorbusha.features.mail.domain.outgoing import OutgoingFile, OutgoingMessage, compose
from gorbusha.features.mail.domain.parsing import has_files, parse_message
from gorbusha.features.mail.domain.triage_rules import Addressed, Signals, triage_by_rules
from gorbusha.features.mail.infrastructure.imap import ImapSession
from gorbusha.features.mail.infrastructure.imap_replies import (
    copied_uid,
    fetched_flags,
    fetched_messages,
    folder_of,
)


def sample() -> bytes:
    message = EmailMessage()
    message["From"] = "=?utf-8?b?0JDQvdC90LAg8J+Yig==?= <anna@example.com>"
    message["To"] = "shop@example.com"
    message["Cc"] = "buyer@example.com"
    message["Subject"] = "=?utf-8?b?0JfQsNC60LDQtyA0MiDwn5qA?="
    message["Message-ID"] = "<m2@example.com>"
    message["In-Reply-To"] = "<m1@example.com>"
    message["References"] = "<m0@example.com> <m1@example.com>"
    message["Date"] = "Mon, 23 Nov 2026 10:00:00 +0000"
    message.set_content("Привет,\n\nво вложении счёт.\n\n> старая цитата")
    message.add_alternative(
        '<p>Привет,<br>во вложении счёт.</p><img src="cid:logo@x">', subtype="html"
    )
    html = message.get_body(("html",))
    assert html is not None
    html.add_related(b"\x89PNG\r\n\x1a\n", maintype="image", subtype="png", cid="<logo@x>")
    message.add_attachment(b"%PDF-1.4", maintype="application", subtype="pdf", filename="счёт.pdf")
    return message.as_bytes()


def test_a_fetched_message_keeps_headers_bodies_pictures_and_files() -> None:
    parsed = parse_message(sample())

    assert (parsed.from_name, parsed.from_address) == ("Анна 😊", "anna@example.com")
    assert parsed.subject == "Заказ 42 🚀"
    assert [item.address for item in parsed.cc] == ["buyer@example.com"]
    assert parsed.thread_key == "m0@example.com"
    assert (parsed.in_reply_to, parsed.reference_ids) == (
        "m1@example.com",
        "m0@example.com m1@example.com",
    )
    assert parsed.snippet == "Привет, во вложении счёт."
    assert parsed.body_html is not None
    assert "cid:logo@x" in parsed.body_html
    assert sorted((a.filename, a.content_id) for a in parsed.attachments) == [
        ("image.png", "logo@x"),
        ("счёт.pdf", None),
    ]
    assert has_files(parsed)
    assert not parsed.bulk


def test_an_outgoing_message_carries_html_text_pictures_files_and_the_thread() -> None:
    picture = "4f1d2c3b-0000-4000-8000-000000000001"
    raw = compose(
        OutgoingMessage(
            sender="shop@x-trajectory.ru",
            sender_name="ООО Ромашка",
            to=("anna@example.com",),
            cc=(),
            subject="Re: Заказ 42 🚀",
            html=f'<p>Спасибо 🙏</p><img data-mail-attachment="{picture}" src="https://s3/x">',
            text="",
            in_reply_to="m2@example.com",
            references="m0@example.com m2@example.com",
        ),
        [
            OutgoingFile(picture, "logo.png", "image/png", b"\x89PNG\r\n\x1a\n", inline=True),
            OutgoingFile("f", "договор.pdf", "application/pdf", b"%PDF-1.4", inline=False),
        ],
        "new@x-trajectory.ru",
    )
    message = message_from_bytes(raw, policy=policy.default)
    parsed = parse_message(raw)

    assert message["In-Reply-To"] == "<m2@example.com>"
    assert message["Message-ID"] == "<new@x-trajectory.ru>"
    assert parsed.subject == "Re: Заказ 42 🚀"
    assert parsed.body_text.strip() == "Спасибо 🙏"
    assert parsed.body_html is not None
    assert f"cid:{picture}" in parsed.body_html
    assert "https://s3/x" not in parsed.body_html
    assert sorted(a.filename for a in parsed.attachments) == ["logo.png", "договор.pdf"]


class Recorded:
    """An `imaplib` connection that records its UID commands."""

    def __init__(self) -> None:
        self.commands: list[tuple[str, ...]] = []

    def uid(self, command: str, *args: str) -> tuple[str, list[Any]]:
        self.commands.append((command, *args))
        return "OK", []


def test_reading_messages_never_marks_them_seen_on_the_server() -> None:
    connection = Recorded()
    ImapSession(cast(imaplib.IMAP4_SSL, connection)).fetch([7, 8])

    assert connection.commands == [("FETCH", "7,8", "(UID FLAGS RFC822.SIZE BODY.PEEK[])")]


def test_imap_replies_are_read() -> None:
    sent = folder_of(b'(\\HasNoChildren \\Sent) "/" "&BB4EQgQ,BEAEMAQyBDsENQQ9BD0ESwQ1-"')
    hidden = folder_of(b'(\\Noselect \\HasChildren) "/" "[Gmail]"')
    named = folder_of(b'(\\HasNoChildren) "." "Spam"')
    parts = [(b"1 (UID 42 FLAGS (\\Seen \\Flagged) RFC822.SIZE 3 BODY[] {3}", b"abc"), b")"]

    assert sent is not None
    assert (sent.name, sent.role) == ("Отправленные", "sent")
    assert hidden is None
    assert named is not None
    assert named.role == "spam"
    assert [(m.uid, sorted(m.flags), m.raw) for m in fetched_messages(parts)] == [
        (42, ["\\Flagged", "\\Seen"], b"abc")
    ]
    assert fetched_flags([b"3 (UID 9 FLAGS (\\Answered))"]) == {9: frozenset({"\\Answered"})}
    assert copied_uid([b"[COPYUID 1700000000 42 105] Moved"]) == 105


def signals(*, bulk: bool, addressed: Addressed) -> Signals:
    return Signals(
        bulk=bulk,
        addressed=addressed,
        owner_replied_before=3,
        dismissed_before=0,
        confirmed_before=0,
        answered=False,
        outgoing=False,
    )


def test_rules_never_promote_a_newsletter_or_a_copy() -> None:
    assert triage_by_rules(signals(bulk=True, addressed=Addressed.TO)).triage == "low"
    assert triage_by_rules(signals(bulk=False, addressed=Addressed.CC)).triage == "fyi"
    assert triage_by_rules(signals(bulk=False, addressed=Addressed.TO)).triage == "needs_you"
