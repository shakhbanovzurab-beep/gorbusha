"""Mail over the run's slot and an SMTP server in the test process."""

from dataclasses import dataclass
from uuid import UUID

from cryptography.fernet import Fernet
from prometheus_client import CollectorRegistry
from pydantic import HttpUrl, SecretStr

from gorbusha.core.config.sections import EmailSettings, SmtpSecurity
from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.email.check import MAIL_CHECK
from gorbusha.core.email.delivery import MailDelivery
from gorbusha.core.email.links import UnsubscribeLinks
from gorbusha.core.email.messages import EmailKind
from gorbusha.core.email.port import EmailMetrics, EmailPort
from gorbusha.core.email.smtp import SmtpSender
from gorbusha.core.email.templates import EmailRenderer, EmailTemplate, EmailTemplates

MAIL_KEY = SecretStr(Fernet.generate_key().decode())
LINK_SECRET = SecretStr("test-link-secret-of-at-least-32-chars")
DRAFT_SECRET = SecretStr("draft-jwt-secret-for-the-test")
USER_ID = UUID("0190f0f0-0000-7000-8000-0000000000c1")
ACCOUNT_MAILBOX = "account@gorbusha.example"
NOTIFICATIONS_MAILBOX = "info@gorbusha.example"
CODE_MAIL = EmailTemplate(
    key="probe.code",
    body="{{ e.heading(t.heading) }}{{ e.code(p.code) }}"
    "{% call e.paragraph() %}{{ t.lead }}{% endcall %}",
    texts={
        "en": {"subject": "Your code {code}", "preheader": "Use it within 10 minutes.",
               "heading": "Confirm your email", "lead": "Hello, {name}."},
        "ru": {"subject": "Ваш код {code}", "preheader": "Введите его в течение 10 минут.",
               "heading": "Подтвердите почту", "lead": "Здравствуйте, {name}."},
    },
)  # fmt: skip


@dataclass
class MailBench:
    """The port, the delivery and what a test inspects."""

    port: EmailPort
    delivery: MailDelivery
    key_ring: FernetKeyRing
    registry: CollectorRegistry

    def sample(self, kind: str, outcome: str) -> float:
        """How many mails of the kind reached the outcome."""
        labels = {"kind": kind, "outcome": outcome}
        return self.registry.get_sample_value("gorbusha_email_messages_total", labels) or 0.0


def mail_settings(smtp_port: int) -> EmailSettings:
    """Mail to the test server, from two mailboxes without login."""
    return EmailSettings(
        smtp_host="127.0.0.1", smtp_port=smtp_port, smtp_security=SmtpSecurity.NONE,
        smtp_account_user=ACCOUNT_MAILBOX, smtp_notifications_user=NOTIFICATIONS_MAILBOX,
        smtp_account_password=None, smtp_notifications_password=None,
        public_base_url=HttpUrl("https://gorbusha.example"),
        support_email="support@gorbusha.example",
        email_sender_name="Gorbusha", email_link_secret=LINK_SECRET,
        draft_unsubscribe_secret=DRAFT_SECRET,
    )  # fmt: skip


def mail_bench(transactions: Transactions, smtp_port: int, *, delivery: bool = True) -> MailBench:
    """Mail of a process sending to the port; `delivery=False` is EMAIL_DELIVERY_ENABLED=false."""
    registry = CollectorRegistry()
    metrics = EmailMetrics(registry)
    # Один ключ на прогон: процессы одного развёртывания делят кольцо ключей.
    key_ring = FernetKeyRing(MAIL_KEY)
    templates = EmailTemplates()
    templates.install([MAIL_CHECK, CODE_MAIL])
    settings = mail_settings(smtp_port)
    sender = SmtpSender(settings)
    renderer = EmailRenderer(templates, str(settings.public_base_url), settings.support_email)
    domains = {kind: sender.mailbox(kind).domain for kind in EmailKind}
    sending = MailDelivery(transactions, renderer, sender if delivery else None, key_ring, metrics)
    port = EmailPort(key_ring, domains, mail_links(), metrics)
    return MailBench(port, sending, key_ring, registry)


def mail_links() -> UnsubscribeLinks:
    """Links signed with the test secret, the draft's read with its test secret."""
    return UnsubscribeLinks("https://gorbusha.example", LINK_SECRET, DRAFT_SECRET)
