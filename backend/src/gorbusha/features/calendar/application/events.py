"""Account calendar events: list a range, create, change and cancel (G8.5)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import or_, select

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.calendar.contracts import EventCancelled, EventChanged, EventCreated
from gorbusha.features.calendar.infrastructure.records import Calendar, Event

MAX_TITLE = 200
DISPLAYS = frozenset({"auto", "background"})


@dataclass(frozen=True, slots=True)
class EventFacts:
    id: UUID
    title: str
    description: str
    starts_at: datetime
    ends_at: datetime | None
    all_day: bool
    display: str
    group_id: str | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class EventDraft:
    title: str
    starts_at: datetime
    ends_at: datetime | None = None
    all_day: bool = False
    description: str = ""
    display: str = "auto"
    group_id: str | None = None


class CalendarEvents:
    """One account's calendar events."""

    def __init__(self, transactions: HomeTransactions, outbox: EventOutbox) -> None:
        self._transactions = transactions
        self._outbox = outbox

    async def list(
        self, home: Home, account_id: UUID, start: datetime, end: datetime
    ) -> tuple[EventFacts, ...]:
        """Events overlapping the window, earliest first."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=account_id), read_only=True
        ) as session:
            rows = list(
                await session.scalars(
                    select(Event)
                    .where(
                        Event.account_id == account_id,
                        Event.starts_at < end,
                        or_(Event.ends_at.is_(None), Event.ends_at >= start),
                    )
                    .order_by(Event.starts_at, Event.id)
                )
            )
        return tuple(facts(row) for row in rows)

    async def get(self, home: Home, account_id: UUID, event_id: UUID) -> EventFacts:
        """One event of the account; a missing or foreign one is 404."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=account_id), read_only=True
        ) as session:
            row = await session.get(Event, event_id)
            if row is None or row.account_id != account_id:
                raise not_found()
            return facts(row)

    async def create(
        self, home: Home, account_id: UUID, user_id: UUID, draft: EventDraft
    ) -> EventFacts:
        """Create the event in the account's default calendar."""
        _check(draft)
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(home, user_id, account_id)) as session:
            calendar = await session.scalar(
                select(Calendar).where(
                    Calendar.account_id == account_id, Calendar.is_default.is_(True)
                )
            )
            if calendar is None:
                calendar = Calendar(id=new_id(), account_id=account_id, name="Календарь")
                session.add(calendar)
                await session.flush()
            row = Event(
                id=new_id(),
                calendar_id=calendar.id,
                account_id=account_id,
                created_by=user_id,
                title=draft.title.strip(),
                description=draft.description,
                starts_at=draft.starts_at,
                ends_at=draft.ends_at,
                all_day=draft.all_day,
                display=draft.display,
                group_id=draft.group_id,
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            await self._outbox.add(
                session,
                EventCreated(event_id=row.id, account_id=account_id, starts_at=row.starts_at),
            )
            await session.flush()
        return facts(row)

    async def update(
        self, home: Home, account_id: UUID, event_id: UUID, draft: EventDraft
    ) -> EventFacts:
        """Replace the event's fields; a missing event or another account is 404."""
        _check(draft)
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
            row = await session.get(Event, event_id, with_for_update=True)
            if row is None or row.account_id != account_id:
                raise not_found()
            row.title = draft.title.strip()
            row.description = draft.description
            row.starts_at = draft.starts_at
            row.ends_at = draft.ends_at
            row.all_day = draft.all_day
            row.display = draft.display
            row.group_id = draft.group_id
            row.updated_at = datetime.now(UTC)
            await self._outbox.add(
                session,
                EventChanged(event_id=row.id, account_id=account_id, starts_at=row.starts_at),
            )
        return facts(row)

    async def delete(self, home: Home, account_id: UUID, event_id: UUID) -> None:
        """Cancel the event."""
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
            row = await session.get(Event, event_id, with_for_update=True)
            if row is None or row.account_id != account_id:
                raise not_found()
            await self._outbox.add(
                session,
                EventCancelled(event_id=row.id, account_id=account_id, starts_at=row.starts_at),
            )
            await session.delete(row)


def _check(draft: EventDraft) -> None:
    if not 1 <= len(draft.title.strip()) <= MAX_TITLE:
        raise AppError("event_title_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    if draft.display not in DISPLAYS:
        raise AppError("event_display_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    if draft.ends_at is not None and draft.ends_at < draft.starts_at:
        raise AppError("event_time_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)


def facts(row: Event) -> EventFacts:
    return EventFacts(
        id=row.id,
        title=row.title,
        description=row.description,
        starts_at=row.starts_at,
        ends_at=row.ends_at,
        all_day=row.all_day,
        display=row.display,
        group_id=row.group_id,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def not_found() -> AppError:
    return AppError("event_not_found", HTTPStatus.NOT_FOUND)
