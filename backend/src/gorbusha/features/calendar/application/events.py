"""Account calendar events: list a range, create, change and cancel (G8.5 upgrade).

An event may carry a colour, a category, a priority, real platform links, reminders and a
recurrence. A recurring event is stored once; the list expands its occurrences in the asked
window so the cabinet's grid shows the right blocks without duplicating rows.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.calendar.application.categories import CalendarCategories, CategoryFacts
from gorbusha.features.calendar.application.links import CalendarLinks, LinkFacts
from gorbusha.features.calendar.application.recurrence import as_utc, occurrences, zone_of
from gorbusha.features.calendar.contracts import EventCancelled, EventChanged, EventCreated
from gorbusha.features.calendar.infrastructure.records import (
    Calendar,
    CalendarCategory,
    Event,
    EventReminder,
    Recurrence,
    ReminderDelivery,
)
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER
from gorbusha.features.meetings.contracts import ROOM_LINKS
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind, Viewer

MAX_TITLE = 200
COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")
DISPLAYS = frozenset({"auto", "background"})
PRIORITIES = frozenset({"none", "low", "medium", "high"})
FREQUENCIES = frozenset({"daily", "weekly", "monthly", "yearly"})
MAX_REMINDER_MINUTES = 10_080


@dataclass(frozen=True, slots=True)
class RecurrenceFacts:
    frequency: str
    interval: int
    until: datetime | None
    count: int | None


@dataclass(frozen=True, slots=True)
class RecurrenceDraft:
    frequency: str
    interval: int = 1
    until: datetime | None = None
    count: int | None = None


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
    color: str | None
    category_id: UUID | None
    category_name: str | None
    category_color: str | None
    priority: str
    reminders: tuple[int, ...]
    recurrence: RecurrenceFacts | None
    linked_type: str | None
    linked_id: UUID | None
    link: LinkFacts | None
    occurrence_id: str
    series_id: UUID | None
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
    color: str | None = None
    category_id: UUID | None = None
    priority: str = "none"
    reminders: tuple[int, ...] = ()
    recurrence: RecurrenceDraft | None = None
    linked_type: str | None = None
    linked_id: UUID | None = None


@dataclass(frozen=True, slots=True)
class _Refs:
    """Everything one list needs beside the event rows."""

    calendars: Mapping[UUID, str | None]
    recurrences: Mapping[UUID, RecurrenceFacts]
    reminders: Mapping[UUID, list[int]]
    categories: Mapping[UUID, CalendarCategory]


async def _load_refs(session: AsyncSession, account_id: UUID, rows: list[Event]) -> _Refs:
    ids = [row.id for row in rows]
    calendars = {
        calendar_row[0]: calendar_row[1]
        for calendar_row in await session.execute(
            select(Calendar.id, Calendar.timezone).where(
                Calendar.id.in_({item.calendar_id for item in rows})
            )
        )
    }
    recurrences = {
        recurrence_row.event_id: RecurrenceFacts(
            recurrence_row.frequency,
            recurrence_row.interval,
            recurrence_row.until,
            recurrence_row.count,
        )
        for recurrence_row in await session.scalars(
            select(Recurrence).where(Recurrence.event_id.in_(ids))
        )
    }
    reminders: dict[UUID, list[int]] = {}
    for reminder_row in await session.scalars(
        select(EventReminder).where(EventReminder.event_id.in_(ids))
    ):
        reminders.setdefault(reminder_row.event_id, []).append(reminder_row.minutes_before)
    categories = {
        category_row.id: category_row
        for category_row in await session.scalars(
            select(CalendarCategory).where(
                CalendarCategory.account_id == account_id,
                CalendarCategory.id.in_(
                    {row.category_id for row in rows if row.category_id is not None}
                ),
            )
        )
    }
    return _Refs(calendars, recurrences, reminders, categories)


def _expand(rows: list[Event], refs: _Refs, start: datetime, end: datetime) -> list[EventFacts]:
    found: list[EventFacts] = []
    for row in rows:
        category = None if row.category_id is None else refs.categories.get(row.category_id)
        recurrence = refs.recurrences.get(row.id)
        if recurrence is not None:
            zone = zone_of(refs.calendars.get(row.calendar_id))
            found.extend(
                _row_facts(
                    row,
                    occurrence.starts_at,
                    occurrence.ends_at,
                    recurring=True,
                    category=category,
                    reminders=refs.reminders.get(row.id, []),
                    recurrence=recurrence,
                    link=None,
                )
                for occurrence in occurrences(
                    row.starts_at, row.ends_at, recurrence, zone, start, end
                )
            )
        elif row.starts_at < end and (row.ends_at is None or row.ends_at >= start):
            found.append(
                _row_facts(
                    row,
                    row.starts_at,
                    row.ends_at,
                    recurring=False,
                    category=category,
                    reminders=refs.reminders.get(row.id, []),
                    recurrence=None,
                    link=None,
                )
            )
    return found


class CalendarEvents:
    """One account's calendar events, their categories, reminders and links."""

    def __init__(
        self,
        transactions: HomeTransactions,
        outbox: EventOutbox,
        ports: PortDirectory | None = None,
    ) -> None:
        self._transactions = transactions
        self._outbox = outbox
        self._ports = ports
        self._categories = CalendarCategories(transactions)
        self._links = CalendarLinks(ports) if ports is not None else None

    async def categories(self, home: Home, account_id: UUID) -> tuple[CategoryFacts, ...]:
        """The account's categories, with the defaults made on first use."""
        return await self._categories.list(home, account_id)

    async def list(
        self,
        home: Home,
        account_id: UUID,
        start: datetime,
        end: datetime,
        *,
        text: str | None = None,
    ) -> tuple[EventFacts, ...]:
        """Occurrences overlapping the window, earliest first, optionally matching the text."""
        start, end = as_utc(start), as_utc(end)
        async with self._transactions.begin(
            TenancyScope(home, org_id=account_id), read_only=True
        ) as session:
            statement = select(Event).where(Event.account_id == account_id, Event.starts_at < end)
            if text:
                escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                pattern = f"%{escaped}%"
                statement = statement.where(
                    or_(
                        Event.title.ilike(pattern, escape="\\"),
                        Event.description.ilike(pattern, escape="\\"),
                    )
                )
            rows = list(await session.scalars(statement.order_by(Event.starts_at, Event.id)))
            if not rows:
                return ()
            refs = await _load_refs(session, account_id, rows)
        found = _expand(rows, refs, start, end)
        return tuple(sorted(found, key=lambda item: (item.starts_at, item.id)))

    async def get(self, home: Home, account_id: UUID, user_id: UUID, event_id: UUID) -> EventFacts:
        """One event of the account, with its platform link title resolved."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=account_id), read_only=True
        ) as session:
            row = await session.get(Event, event_id)
            if row is None or row.account_id != account_id:
                raise not_found()
            recurrence = await session.get(Recurrence, event_id)
            reminders = tuple(
                await session.scalars(
                    select(EventReminder.minutes_before)
                    .where(EventReminder.event_id == event_id)
                    .order_by(EventReminder.minutes_before)
                )
            )
            category = (
                None
                if row.category_id is None
                else await session.get(CalendarCategory, row.category_id)
            )
            link = await self._resolve_link(session, account_id, user_id, row)
            return _row_facts(
                row,
                row.starts_at,
                row.ends_at,
                recurring=False,
                category=category,
                reminders=reminders,
                recurrence=(
                    None
                    if recurrence is None
                    else RecurrenceFacts(
                        recurrence.frequency,
                        recurrence.interval,
                        recurrence.until,
                        recurrence.count,
                    )
                ),
                link=link,
            )

    async def create(
        self, home: Home, account_id: UUID, user_id: UUID, draft: EventDraft
    ) -> EventFacts:
        """Create the event in the account's default calendar."""
        draft = _normalized(draft)
        _check(draft)
        auto_room = draft.linked_type == "room" and draft.linked_id is None
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(home, user_id, account_id)) as session:
            calendar = await self._calendar(session, account_id, user_id)
            category = await self._category(session, account_id, draft.category_id)
            link = await self._check_link(session, account_id, user_id, draft, strict=True)
            row = Event(
                id=new_id(), calendar_id=calendar.id, account_id=account_id,
                created_by=user_id, title=draft.title.strip(), description=draft.description,
                starts_at=draft.starts_at, ends_at=draft.ends_at, all_day=draft.all_day,
                display=draft.display, group_id=draft.group_id, color=draft.color,
                category_id=draft.category_id, priority=draft.priority,
                linked_type=draft.linked_type, linked_id=draft.linked_id,
                created_at=now, updated_at=now,
            )  # fmt: skip
            session.add(row)
            await self._write_parts(session, row, draft)
            await self._outbox.add(
                session,
                EventCreated(event_id=row.id, account_id=account_id, starts_at=row.starts_at),
            )
            await session.flush()
            if auto_room:
                link = await self._open_room(session, user_id, account_id, row)
            return _row_facts(
                row,
                row.starts_at,
                row.ends_at,
                recurring=False,
                category=category,
                reminders=draft.reminders,
                recurrence=draft.recurrence,
                link=link,
            )

    async def update(
        self, home: Home, account_id: UUID, user_id: UUID, event_id: UUID, draft: EventDraft
    ) -> EventFacts:
        """Replace the event's fields and its reminders, recurrence and link."""
        draft = _normalized(draft)
        _check(draft)
        if draft.linked_type == "event" and draft.linked_id == event_id:
            raise AppError("event_link_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        auto_room = draft.linked_type == "room" and draft.linked_id is None
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
            row = await session.get(Event, event_id, with_for_update=True)
            if row is None or row.account_id != account_id:
                raise not_found()
            category = await self._category(session, account_id, draft.category_id)
            link = await self._check_link(
                session, account_id, user_id, draft, strict=True, room_owner_id=row.created_by
            )
            row.title = draft.title.strip()
            row.description = draft.description
            row.starts_at = draft.starts_at
            row.ends_at = draft.ends_at
            row.all_day = draft.all_day
            row.display = draft.display
            row.group_id = draft.group_id
            row.color = draft.color
            row.category_id = draft.category_id
            row.priority = draft.priority
            row.linked_type = draft.linked_type
            row.linked_id = draft.linked_id
            row.updated_at = datetime.now(UTC)
            await session.execute(delete(EventReminder).where(EventReminder.event_id == event_id))
            await session.execute(delete(Recurrence).where(Recurrence.event_id == event_id))
            await session.execute(
                delete(ReminderDelivery).where(
                    ReminderDelivery.event_id == event_id,
                    ReminderDelivery.delivered_at.is_(None),
                )
            )
            await self._write_parts(session, row, draft)
            if auto_room:
                link = await self._open_room(session, row.created_by, account_id, row)
            await self._outbox.add(
                session,
                EventChanged(event_id=row.id, account_id=account_id, starts_at=row.starts_at),
            )
            return _row_facts(
                row,
                row.starts_at,
                row.ends_at,
                recurring=False,
                category=category,
                reminders=draft.reminders,
                recurrence=draft.recurrence,
                link=link,
            )

    async def delete(self, home: Home, account_id: UUID, event_id: UUID) -> None:
        """Cancel the event; its reminders and recurrence cascade."""
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
            row = await session.get(Event, event_id, with_for_update=True)
            if row is None or row.account_id != account_id:
                raise not_found()
            await self._outbox.add(
                session,
                EventCancelled(event_id=row.id, account_id=account_id, starts_at=row.starts_at),
            )
            await session.delete(row)

    async def _calendar(self, session: AsyncSession, account_id: UUID, user_id: UUID) -> Calendar:
        calendar = await session.scalar(
            select(Calendar).where(Calendar.account_id == account_id, Calendar.is_default.is_(True))
        )
        if calendar is None:
            zone = await self._zone(session, user_id)
            calendar = Calendar(id=new_id(), account_id=account_id, name="Календарь", timezone=zone)
            session.add(calendar)
            await session.flush()
        return calendar

    async def _zone(self, session: AsyncSession, user_id: UUID) -> str:
        """The person's own zone, so a weekly 09:00 stays 09:00 across DST."""
        readers = () if self._ports is None else self._ports.all(ACCOUNT_PROFILE_READER)
        if not readers:
            return "UTC"
        profile = await readers[0].profile(session, user_id)
        return "UTC" if profile is None or not profile.timezone else profile.timezone

    async def _category(
        self, session: AsyncSession, account_id: UUID, category_id: UUID | None
    ) -> CalendarCategory | None:
        if category_id is None:
            return None
        category = await session.get(CalendarCategory, category_id)
        if category is None or category.account_id != account_id:
            raise AppError("calendar_category_not_found", HTTPStatus.NOT_FOUND)
        return category

    async def _write_parts(self, session: AsyncSession, row: Event, draft: EventDraft) -> None:
        for minutes in draft.reminders:
            session.add(
                EventReminder(event_id=row.id, minutes_before=minutes, account_id=row.account_id)
            )
        if draft.recurrence is not None:
            session.add(
                Recurrence(
                    event_id=row.id, account_id=row.account_id,
                    frequency=draft.recurrence.frequency,
                    interval=draft.recurrence.interval,
                    until=draft.recurrence.until, count=draft.recurrence.count,
                )
            )  # fmt: skip

    async def _account_kind(self, session: AsyncSession, account_id: UUID) -> AccountKind:
        if self._ports is None:
            raise AppError("calendar_links_unavailable", HTTPStatus.CONFLICT)
        facts = await self._ports.get(ACCOUNT_READER).account(session, account_id)
        if facts is None:
            raise AppError("calendar_account_not_found", HTTPStatus.NOT_FOUND)
        return facts.kind

    async def _check_link(  # noqa: PLR0913 — who, which account, the draft and the room owner
        self,
        session: AsyncSession,
        account_id: UUID,
        user_id: UUID,
        draft: EventDraft,
        *,
        strict: bool,
        room_owner_id: UUID | None = None,
    ) -> LinkFacts | None:
        if draft.linked_type is None and draft.linked_id is None:
            return None
        if draft.linked_type == "room" and draft.linked_id is None:
            return None
        if self._links is None:
            if strict:
                raise AppError("calendar_links_unavailable", HTTPStatus.CONFLICT)
            return None
        kind = await self._account_kind(session, account_id)
        return await self._links.resolve(
            session,
            _viewer(account_id, user_id),
            account_id,
            kind,
            draft.linked_type,
            draft.linked_id,
            strict=strict,
            room_owner_id=room_owner_id,
        )

    async def _open_room(
        self,
        session: AsyncSession,
        owner_id: UUID,
        account_id: UUID,
        row: Event,
    ) -> LinkFacts:
        """The event's new video room, made once and kept by its id."""
        if self._ports is None:
            raise AppError("calendar_links_unavailable", HTTPStatus.CONFLICT)
        room = await self._ports.get(ROOM_LINKS).open_for_event(
            session, owner_id, account_id, str(row.id), row.title
        )
        row.linked_type, row.linked_id = "room", room.room_id
        return LinkFacts("room", room.room_id, row.title, room.url)

    async def _resolve_link(
        self, session: AsyncSession, account_id: UUID, user_id: UUID, row: Event
    ) -> LinkFacts | None:
        if self._links is None or row.linked_type is None or row.linked_id is None:
            return None
        kind = await self._account_kind(session, account_id)
        return await self._links.resolve(
            session,
            _viewer(account_id, user_id),
            account_id,
            kind,
            row.linked_type,
            row.linked_id,
            strict=False,
            room_owner_id=row.created_by,
        )


def _viewer(account_id: UUID, user_id: UUID) -> Viewer:
    return Viewer(user_id=user_id, account_id=account_id)


def _row_facts(  # noqa: PLR0913 — one named field per event part
    row: Event,
    starts_at: datetime,
    ends_at: datetime | None,
    *,
    recurring: bool,
    category: CalendarCategory | None,
    reminders: tuple[int, ...] | list[int],
    recurrence: RecurrenceFacts | RecurrenceDraft | None,
    link: LinkFacts | None,
) -> EventFacts:
    return EventFacts(
        id=row.id,
        title=row.title,
        description=row.description,
        starts_at=starts_at,
        ends_at=ends_at,
        all_day=row.all_day,
        display=row.display,
        group_id=row.group_id,
        color=row.color,
        category_id=row.category_id,
        category_name=None if category is None else category.name,
        category_color=None if category is None else category.color,
        priority=row.priority,
        reminders=tuple(sorted(set(reminders))),
        recurrence=(
            None
            if recurrence is None
            else RecurrenceFacts(
                recurrence.frequency, recurrence.interval, recurrence.until, recurrence.count
            )
        ),
        linked_type=row.linked_type,
        linked_id=row.linked_id,
        link=link,
        occurrence_id=f"{row.id}:{starts_at.isoformat()}" if recurring else str(row.id),
        series_id=row.id if recurring else None,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _normalized(draft: EventDraft) -> EventDraft:
    """The draft in UTC, so a client without an offset cannot break a comparison."""
    return replace(
        draft,
        starts_at=as_utc(draft.starts_at),
        ends_at=None if draft.ends_at is None else as_utc(draft.ends_at),
        recurrence=(
            None
            if draft.recurrence is None
            else replace(
                draft.recurrence,
                until=(None if draft.recurrence.until is None else as_utc(draft.recurrence.until)),
            )
        ),
    )


def _check(draft: EventDraft) -> None:
    """Refuse an event whose fields or recurrence break the calendar's rules."""
    _check_fields(draft)
    _check_link(draft)
    _check_recurrence(draft)


def _check_fields(draft: EventDraft) -> None:
    if not 1 <= len(draft.title.strip()) <= MAX_TITLE:
        raise AppError("event_title_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    if draft.display not in DISPLAYS:
        raise AppError("event_display_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    if draft.ends_at is not None and draft.ends_at < draft.starts_at:
        raise AppError("event_time_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    if draft.color is not None and not COLOR.fullmatch(draft.color):
        raise AppError("event_color_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    if draft.priority not in PRIORITIES:
        raise AppError("event_priority_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    if any(not 0 <= minutes <= MAX_REMINDER_MINUTES for minutes in draft.reminders):
        raise AppError("event_reminder_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)


def _check_link(draft: EventDraft) -> None:
    if (draft.linked_type is None) != (draft.linked_id is None) and not (
        draft.linked_type == "room" and draft.linked_id is None
    ):
        raise AppError("event_link_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)


def _check_recurrence(draft: EventDraft) -> None:
    recurrence = draft.recurrence
    if recurrence is None:
        return
    if recurrence.frequency not in FREQUENCIES or recurrence.interval < 1:
        raise AppError("event_recurrence_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    if recurrence.count is not None and recurrence.count < 1:
        raise AppError("event_recurrence_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)


def not_found() -> AppError:
    return AppError("event_not_found", HTTPStatus.NOT_FOUND)
