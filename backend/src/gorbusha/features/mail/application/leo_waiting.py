"""«Waiting for you»: the messages Leo says need the person, and the person's handling of them.

A message waits while its verdict (the person's own, else Leo's) is `needs_you`, it is not
done, not snoozed, and in the inbox or Sent. An incoming message is handled once the person
answered it — the `\\Answered` flag or a later message of theirs in the conversation. Every
correction counts for its sender: Leo's next readings of that sender see the tally.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Any, Final
from uuid import UUID

from sqlalchemy import and_, case, exists, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.mail.application.facts import MessageFacts
from gorbusha.features.mail.application.message_details import facts_of
from gorbusha.features.mail.infrastructure.message_records import Folder, Message
from gorbusha.features.mail.infrastructure.reading_records import Reading, SenderFeedback

WAITING_MAX: Final = 200
ACTIONS: Final = frozenset({"done", "undo", "snooze", "dismiss", "confirm"})


@dataclass(frozen=True, slots=True)
class ReadingFacts:
    message_id: UUID
    status: str
    source: str | None
    triage: str | None
    leo_triage: str | None
    urgency: str | None
    reason: str
    action: str
    consequence: str
    summary: str
    reply_by: datetime | None
    details: dict[str, Any]
    error: str | None
    done_at: datetime | None
    snoozed_until: datetime | None


@dataclass(frozen=True, slots=True)
class WaitingItem:
    message: MessageFacts
    reading: ReadingFacts
    outgoing: bool


class LeoWaiting:
    """The waiting list and the person's corrections."""

    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    async def waiting(self, org_id: UUID) -> tuple[WaitingItem, ...]:
        now = datetime.now(UTC)
        later = aliased(Message)
        later_folder = aliased(Folder)
        answered_later = exists().where(
            later.org_id == org_id,
            later.thread_key == Message.thread_key,
            later.sent_at > Message.sent_at,
            later_folder.id == later.folder_id,
            later_folder.role == "sent",
        )
        verdict = func.coalesce(Reading.user_triage, Reading.triage)
        statement = (
            select(Message, Reading, Folder.role)
            .join(Reading, Reading.message_id == Message.id)
            .join(Folder, Folder.id == Message.folder_id)
            .where(
                Message.org_id == org_id,
                ~Message.deleted,
                Reading.status == "ready",
                verdict == "needs_you",
                Reading.done_at.is_(None),
                or_(Reading.snoozed_until.is_(None), Reading.snoozed_until <= now),
                Folder.role.in_(("inbox", "sent")),
                or_(
                    Folder.role == "sent",
                    and_(~Message.answered, ~answered_later),
                    Reading.user_triage == "needs_you",
                ),
            )
            .order_by(
                Reading.reply_by.asc().nulls_last(),
                case({"high": 0, "medium": 1}, value=Reading.urgency, else_=2),
                Message.sent_at.desc(),
            )
            .limit(WAITING_MAX)
        )
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            rows = (await session.execute(statement)).all()
        return tuple(
            WaitingItem(
                facts_of(message, (), reading, None), reading_facts(reading), role == "sent"
            )
            for message, reading, role in rows
        )

    async def reading(self, org_id: UUID, message_id: UUID) -> ReadingFacts | None:
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            row = await session.scalar(
                select(Reading).where(Reading.message_id == message_id, Reading.org_id == org_id)
            )
        return None if row is None else reading_facts(row)

    async def act(
        self, org_id: UUID, message_id: UUID, action: str, until: datetime | None
    ) -> ReadingFacts:
        """Mark done, undo, snooze, dismiss from the list, or confirm it belongs there."""
        if action not in ACTIONS:
            raise AppError("action_unknown", HTTPStatus.UNPROCESSABLE_CONTENT)
        if action == "snooze" and (until is None or until <= datetime.now(UTC)):
            raise AppError("snooze_in_past", HTTPStatus.UNPROCESSABLE_CONTENT)
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            found = (
                await session.execute(
                    select(Reading, Message.from_address)
                    .join(Message, Message.id == Reading.message_id)
                    .where(Reading.message_id == message_id, Reading.org_id == org_id)
                    .with_for_update(of=Reading)
                )
            ).first()
            if found is None:
                raise AppError("reading_not_found", HTTPStatus.NOT_FOUND)
            row, sender = found
            if action == "done":
                row.done_at = now
            elif action == "undo":
                row.done_at, row.snoozed_until = None, None
            elif action == "snooze":
                row.snoozed_until = until
            elif action == "dismiss":
                row.user_triage = "fyi"
                await _count(session, org_id, sender.lower(), dismissed=1)
            else:
                row.user_triage, row.done_at = "needs_you", None
                await _count(session, org_id, sender.lower(), confirmed=1)
            row.updated_at = now
            return reading_facts(row)

    async def count(self, org_id: UUID) -> int:
        return len(await self.waiting(org_id))


async def _count(
    session: AsyncSession, org_id: UUID, address: str, *, dismissed: int = 0, confirmed: int = 0
) -> None:
    statement = insert(SenderFeedback).values(
        org_id=org_id, address=address[:254], dismissed=dismissed, confirmed=confirmed
    )
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=[SenderFeedback.org_id, SenderFeedback.address],
            set_={
                "dismissed": SenderFeedback.dismissed + dismissed,
                "confirmed": SenderFeedback.confirmed + confirmed,
                "updated_at": func.now(),
            },
        )
    )


def reading_facts(row: Reading) -> ReadingFacts:
    return ReadingFacts(
        message_id=row.message_id,
        status=row.status,
        source=row.source,
        triage=row.user_triage or row.triage,
        leo_triage=row.triage,
        urgency=row.urgency,
        reason=row.reason,
        action=row.action,
        consequence=row.consequence,
        summary=row.summary,
        reply_by=row.reply_by,
        details=dict(row.details or {}),
        error=row.error,
        done_at=row.done_at,
        snoozed_until=row.snoozed_until,
    )
