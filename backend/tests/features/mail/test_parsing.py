"""The MIME parser and outgoing message shape (G8.12)."""

from email import message_from_bytes, policy
from email.message import EmailMessage

from gorbusha.features.mail.domain.parsing import OutgoingMessage, parse_message, sent_message


def sample() -> bytes:
    message = EmailMessage()
    message["From"] = "Анна <anna@example.com>"
    message["To"] = "shop@example.com"
    message["Cc"] = "buyer@example.com"
    message["Subject"] = "Заказ 42"
    message["Message-ID"] = "<m1@example.com>"
    message["Date"] = "Mon, 23 Nov 2026 10:00:00 +0000"
    message.set_content("Привет,\n\nво вложении счёт.")
    message.add_alternative("<p>Привет,<br>во вложении счёт.</p>", subtype="html")
    message.add_attachment(
        b"%PDF-1.4", maintype="application", subtype="pdf", filename="invoice.pdf"
    )
    return message.as_bytes()


def test_a_fetched_message_keeps_its_headers_bodies_and_attachments() -> None:
    parsed = parse_message(sample())

    assert (parsed.from_name, parsed.from_address) == ("Анна", "anna@example.com")
    assert [item.address for item in parsed.to] == ["shop@example.com"]
    assert [item.address for item in parsed.cc] == ["buyer@example.com"]
    assert parsed.subject == "Заказ 42"
    assert "счёт" in parsed.body_text
    assert parsed.body_html is not None
    assert "<p>" in parsed.body_html
    assert [(item.filename, item.content_type) for item in parsed.attachments] == [
        ("invoice.pdf", "application/pdf")
    ]
    assert parsed.thread_key == "m1@example.com"


def test_an_outgoing_message_has_its_headers_and_both_bodies() -> None:
    raw = sent_message(
        OutgoingMessage(
            subject="Re: Заказ",
            sender="shop@x-trajectory.ru",
            to=("anna@example.com",),
            cc=("buyer@example.com",),
            text="Спасибо",
            html="<p>Спасибо</p>",
        )
    )
    message = message_from_bytes(raw, policy=policy.default)

    assert message["From"] == "shop@x-trajectory.ru"
    assert message["To"] == "anna@example.com"
    assert message["Cc"] == "buyer@example.com"
    assert message.get_body(("plain",)).get_content().strip() == "Спасибо"  # type: ignore[union-attr]
    assert message.get_body(("html",)).get_content().strip() == "<p>Спасибо</p>"  # type: ignore[union-attr]
