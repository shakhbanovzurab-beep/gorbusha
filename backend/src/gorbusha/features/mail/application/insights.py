"""Leo's reading of one message: what it says, what to do and a reply to start from.

The mailbox has no model call of its own; this first version reads the message's own text
with a small, deterministic triage so the cabinet's Leo card works on real mail. A later
package may replace it with the agent's model without changing the contract.
"""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from gorbusha.features.mail.infrastructure.message_records import Message

SENTENCE = re.compile(r"(?<=[.!?])\s+")
WAITING = re.compile(
    r"\?|прошу|просим|подтверд|согласу|нужно|необходимо|please|could you|can you|confirm|approve",
    re.IGNORECASE,
)
URGENT = re.compile(r"срочно|как можно скорее|urgent|asap|сегодня|today", re.IGNORECASE)
INVOICE = re.compile(r"счёт|счет|invoice|оплат|payment", re.IGNORECASE)
MEETING = re.compile(r"встреч|созвон|meeting|call|calendar|календар", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class MailInsightSummary:
    message_id: object
    summary: str
    key_points: tuple[str, ...]
    next_step: str | None
    reply_by: datetime | None
    waiting: bool
    priority: str
    draft: str | None


@dataclass(frozen=True, slots=True)
class MailInsight:
    summary: str
    key_points: tuple[str, ...]
    next_step: str | None
    reply_by: datetime | None
    waiting: bool
    priority: str
    labels: tuple[str, ...]
    draft: str | None


def summary_of(message: Message) -> MailInsightSummary:
    """The triage of one message, without its full reading."""
    insight = insight_of(message)
    return MailInsightSummary(
        message.id,
        insight.summary,
        insight.key_points,
        insight.next_step,
        insight.reply_by,
        insight.waiting,
        insight.priority,
        insight.draft,
    )


def _summary(text: str, message: Message) -> tuple[str, list[str]]:
    """The first two sentences, or the message's own hint when it has no body."""
    sentences = [item.strip() for item in SENTENCE.split(text) if item.strip()]
    summary = " ".join(sentences[:2])[:500] or message.snippet or message.subject
    return summary, sentences


def _labels(text: str, *, waiting: bool, urgent: bool) -> tuple[str, ...]:
    """The labels the message earns from its words."""
    labels: list[str] = []
    if waiting:
        labels.append("reply")
    if urgent:
        labels.append("urgent")
    if INVOICE.search(text):
        labels.append("invoice")
    if MEETING.search(text):
        labels.append("meeting")
    return tuple(labels)


def _next_step(text: str, message: Message, *, waiting: bool) -> tuple[str | None, str | None]:
    """The action the message invites and, for a request, a draft reply."""
    if waiting:
        return (
            "Ответить отправителю",
            f"Здравствуйте, {message.from_name or 'коллеги'}!\n\n"
            "Спасибо за письмо. Подтверждаю получение и вернусь с ответом в ближайшее время.\n\n"
            "С уважением",
        )
    if INVOICE.search(text):
        return "Проверить счёт и оплату", None
    if MEETING.search(text):
        return "Проверить встречу в календаре", None
    return None, None


def insight_of(message: Message) -> MailInsight:
    """A short reading of the stored message and the next action it invites."""
    text = " ".join((message.body_text or "").split())
    summary, sentences = _summary(text, message)
    waiting = bool(WAITING.search(text)) or bool(WAITING.search(message.subject))
    urgent = bool(URGENT.search(text)) or bool(URGENT.search(message.subject))
    next_step, draft = _next_step(text, message, waiting=waiting)
    reply_by = (
        message.sent_at + timedelta(days=1) if waiting and message.sent_at is not None else None
    )
    return MailInsight(
        summary=summary,
        key_points=tuple(sentences[:4]),
        next_step=next_step,
        reply_by=reply_by,
        waiting=waiting,
        priority="high" if urgent or waiting else "normal",
        labels=_labels(text, waiting=waiting, urgent=urgent),
        draft=draft,
    )
