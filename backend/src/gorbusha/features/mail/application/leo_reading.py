"""Leo reads every new message of the inbox and the person's sent mail (ADR 0100).

A reading is made once per message, in the background, by the mailbox owner's Leo model; the
day's cap per account and every refusal of the model fall back to the language-neutral rules,
and the reading records why. Messages older than two weeks at their first sync, and beyond the
newest 50 of a first sync, are not read: the person's attention is on what is new.
"""

from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any, Final
from uuid import UUID

import structlog
from sqlalchemy import func, select, update

from gorbusha.core.ai.calls import CallOrigin
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.mail.application.leo_context import (
    MessageContext,
    email_text,
    message_context,
    thread_text,
)
from gorbusha.features.mail.domain.triage_rules import triage_by_rules
from gorbusha.features.mail.infrastructure import leo_prompts as prompts
from gorbusha.features.mail.infrastructure.leo_model import (
    LeoUnavailableError,
    MailModel,
    ModelCall,
)
from gorbusha.features.mail.infrastructure.message_records import Message
from gorbusha.features.mail.infrastructure.reading_records import Reading

FRESH: Final = timedelta(days=14)
FIRST_SYNC_READS: Final = 50
DAILY_MODEL_READS: Final = 400
DEADLINE: Final = timedelta(seconds=60)
TRIAGES: Final = frozenset({"needs_you", "fyi", "low"})
URGENCIES: Final = frozenset({"high", "medium", "low"})
log = structlog.stdlib.get_logger(__name__)

type Enqueue = Callable[[UUID, UUID], Awaitable[None]]
type Announce = Callable[[UUID, dict[str, object]], Awaitable[None]]


class LeoReading:
    """Makes and keeps Leo's readings."""

    def __init__(
        self, transactions: Transactions, model: MailModel, enqueue: Enqueue, announce: Announce
    ) -> None:
        self._transactions = transactions
        self._model = model
        self._enqueue = enqueue
        self._announce = announce

    async def schedule(self, org_id: UUID, message_ids: list[UUID]) -> None:
        """Queue the fresh ones of new messages; mark the rest skipped."""
        since = datetime.now(UTC) - FRESH
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            fresh = list(
                await session.scalars(
                    select(Message.id)
                    .where(Message.id.in_(message_ids), Message.sent_at >= since)
                    .order_by(Message.sent_at.desc())
                    .limit(FIRST_SYNC_READS)
                )
            )
            stale = [item for item in message_ids if item not in set(fresh)]
            if stale:
                await session.execute(
                    update(Reading)
                    .where(Reading.message_id.in_(stale), Reading.status == "pending")
                    .values(status="skipped", updated_at=datetime.now(UTC))
                )
        for message_id in fresh:
            await self._enqueue(org_id, message_id)

    async def read(self, org_id: UUID, message_id: UUID) -> None:
        """Make the message's reading, once."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            reading = await session.get(Reading, message_id)
            if reading is not None and reading.status == "ready":
                return
            context = await message_context(session, org_id, message_id)
            today = await session.scalar(
                select(func.count()).where(
                    Reading.org_id == org_id,
                    Reading.source == "model",
                    Reading.updated_at >= datetime.now(UTC) - timedelta(days=1),
                )
            )
        verdict: dict[str, Any]
        error: str | None = None
        if (today or 0) >= DAILY_MODEL_READS:
            verdict, error = _rules(context), "daily_cap"
        else:
            try:
                verdict = await self._by_model(org_id, context)
            except LeoUnavailableError as refused:
                verdict, error = _rules(context), refused.reason
        await self._save(org_id, message_id, verdict, error)
        await self._announce(org_id, {"type": "mail.reading", "message_id": str(message_id)})

    async def _by_model(self, org_id: UUID, context: MessageContext) -> dict[str, Any]:
        person = await self._model.person(org_id, context.owner_id)
        signals = context.signals
        user = prompts.READING_USER.format(
            today=datetime.now(UTC).date().isoformat(),
            timezone=person.timezone,
            address=context.address,
            direction="sent by the owner" if signals.outgoing else "received",
            addressed={"to": "in To", "cc": "only in Cc", "hidden": "not listed (Bcc or a list)"}[
                signals.addressed
            ],
            sender=f"{context.message.from_name} <{context.message.from_address}>",
            history=(
                f"{context.sender_messages} emails from this sender in the last year; "
                f"the owner wrote to them {signals.owner_replied_before} times"
            ),
            feedback=(
                f"marked not important {signals.dismissed_before} times, "
                f"confirmed important {signals.confirmed_before} times"
            ),
            attachments=", ".join(context.attachments) or "none",
            thread=prompts.untrusted(thread_text(context)),
            email=prompts.untrusted(email_text(context.message)),
        )
        answer = await self._model.ask(
            ModelCall(
                org_id=org_id,
                user_id=context.owner_id,
                feature="mail.reading",
                origin=CallOrigin.BACKGROUND,
                system=prompts.READING_SYSTEM.format(language=_language(person.language)),
                user=user,
                schema_name="mail_reading",
                schema=prompts.READING_SCHEMA,
                max_tokens=1_500,
                deadline=DEADLINE,
            )
        )
        answer["source"] = "model"
        return answer

    async def _save(
        self, org_id: UUID, message_id: UUID, verdict: dict[str, Any], error: str | None
    ) -> None:
        triage = verdict.get("triage") if verdict.get("triage") in TRIAGES else "fyi"
        urgency = verdict.get("urgency") if verdict.get("urgency") in URGENCIES else "low"
        details = {
            key: verdict.get(key, [])
            for key in (
                "key_points",
                "tasks",
                "facts",
                "questions",
                "my_commitments",
                "their_commitments",
            )
        }
        details["reason_code"] = verdict.get("reason_code")
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            row = await session.get(Reading, message_id)
            if row is None:
                row = Reading(message_id=message_id, org_id=org_id)
                session.add(row)
            row.status, row.source = "ready", str(verdict.get("source", "rules"))
            row.triage, row.urgency = triage, urgency
            row.reason = _text(verdict.get("reason"), 500)
            row.action = _text(verdict.get("action"), 500)
            row.consequence = _text(verdict.get("consequence"), 500)
            row.summary = _text(verdict.get("summary"), 1_000)
            row.reply_by = _deadline(verdict.get("reply_by"))
            row.details, row.error, row.updated_at = details, error, now


def _rules(context: MessageContext) -> dict[str, Any]:
    verdict = triage_by_rules(context.signals)
    return {
        "source": "rules",
        "triage": verdict.triage,
        "urgency": verdict.urgency,
        "reason_code": verdict.reason_code,
        "summary": context.message.snippet,
    }


def _text(value: object, limit: int) -> str:
    return str(value).strip()[:limit] if isinstance(value, str) else ""


def _deadline(value: object) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    try:
        if len(text) == 10:
            # Срок днём («до 20 декабря») — конец этого дня, а не его полночь.
            day = date.fromisoformat(text)
            return datetime(day.year, day.month, day.day, 23, 59, tzinfo=UTC)
        moment = datetime.fromisoformat(text)
    except ValueError:
        log.info("Срок ответа модели не разобран")
        return None
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


def _language(code: str) -> str:
    return prompts.LANGUAGE.format(code=code)
