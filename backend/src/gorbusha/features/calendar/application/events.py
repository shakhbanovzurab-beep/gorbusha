"""Account calendar events: list a range, create, change and cancel (G8.5 upgrade).

An event may carry a colour, a category, a priority, real platform links, reminders and a
recurrence. A recurring event is stored once; the list expands its occurrences in the asked
window so the cabinet's grid shows the right blocks without duplicating rows.
"""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.search import fields_condition
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.calendar.application.event_facts import (
    EventFacts,
    EventParts,
    draft_of,
    event_facts,
    event_parts,
    occurrences_of,
    recurrence_facts,
)
from gorbusha.features.calendar.application.event_rows import (
    account_category,
    add_parts,
    default_calendar,
    drop_parts,
    fill,
)
from gorbusha.features.calendar.application.links import CalendarLinks, LinkTarget
from gorbusha.features.calendar.application.pending_rooms import is_pending
from gorbusha.features.calendar.contracts import EventCancelled, EventChanged, EventCreated
from gorbusha.features.calendar.domain.events import EventDraft, checked
from gorbusha.features.calendar.domain.recurrence import Window, as_utc
from gorbusha.features.calendar.infrastructure.records import Event
from gorbusha.features.workspaces.contracts import Viewer


class CalendarEvents:
    """One account's calendar events, their categories, reminders and links."""

    def __init__(
        self, transactions: Transactions, outbox: EventOutbox, ports: PortDirectory
    ) -> None:
        self._transactions = transactions
        self._outbox = outbox
        self._ports = ports
        self._links = CalendarLinks(ports)

    async def list(
        self, account_id: UUID, start: datetime, end: datetime, *, text: str | None = None
    ) -> tuple[EventFacts, ...]:
        """Occurrences overlapping the window, earliest first, optionally matching the text."""
        window = Window(as_utc(start), as_utc(end))
        async with self._transactions.begin(
            TenancyScope(org_id=account_id), read_only=True
        ) as session:
            statement = select(Event).where(
                Event.account_id == account_id, Event.starts_at < window.end
            )
            if text:
                statement = statement.where(
                    fields_condition([Event.title, Event.description], text)
                )
            rows = list(await session.scalars(statement.order_by(Event.starts_at, Event.id)))
            return await occurrences_of(session, account_id, rows, window)

    async def get(self, account_id: UUID, user_id: UUID, event_id: UUID) -> EventFacts:
        """One event of the account, with its platform link title resolved."""
        async with self._transactions.begin(
            TenancyScope(org_id=account_id), read_only=True
        ) as session:
            row = _owned(await session.get(Event, event_id), account_id)
            parts = await event_parts(session, row)
            if row.linked_type is not None and row.linked_id is not None:
                target = LinkTarget(row.linked_type, row.linked_id, row.created_by)
                viewer = Viewer(user_id=user_id, account_id=account_id)
                link = await self._links.find(session, viewer, target)
                parts = replace(parts, link=link)
            return event_facts(row, parts)

    async def create(self, account_id: UUID, user_id: UUID, draft: EventDraft) -> EventFacts:
        """Create the event in the account's default calendar."""
        draft = checked(draft)
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(user_id, account_id)) as session:
            calendar = await default_calendar(session, self._ports, account_id, user_id)
            row = Event(
                id=new_id(),
                calendar_id=calendar.id,
                account_id=account_id,
                created_by=user_id,
                created_at=now,
                updated_at=now,
            )
            parts = await self._parts(session, row, draft, user_id)
            fill(row, draft)
            session.add(row)
            add_parts(session, row, draft)
            await self._outbox.add(
                session,
                EventCreated(event_id=row.id, account_id=account_id, starts_at=row.starts_at),
            )
            await session.flush()
            if draft.wants_room:
                parts = replace(parts, link=await self._links.open_room(session, row, user_id))
            return event_facts(row, parts)

    async def update(
        self, account_id: UUID, user_id: UUID, event_id: UUID, draft: EventDraft
    ) -> EventFacts:
        """Replace the event's fields and its reminders, recurrence and link."""
        draft = checked(draft)
        async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
            row = _owned(await session.get(Event, event_id, with_for_update=True), account_id)
            return await self._save(session, row, user_id, draft)

    async def amend(
        self,
        account_id: UUID,
        user_id: UUID,
        event_id: UUID,
        change: Callable[[EventDraft], EventDraft],
    ) -> EventFacts:
        """Change the event as it is stored now: what the change leaves alone stays."""
        async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
            row = _owned(await session.get(Event, event_id, with_for_update=True), account_id)
            stored = draft_of(event_facts(row, await event_parts(session, row)))
            return await self._save(session, row, user_id, checked(change(stored)))

    async def _save(
        self, session: AsyncSession, row: Event, user_id: UUID, draft: EventDraft
    ) -> EventFacts:
        """Write the checked draft over the locked event, its room following it."""
        if draft.linked_type == "event" and draft.linked_id == row.id:
            raise AppError("event_link_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        parts = await self._parts(session, row, draft, user_id)
        fill(row, draft)
        row.updated_at = datetime.now(UTC)
        await drop_parts(session, row.id)
        add_parts(session, row, draft)
        # Встречу перенесли после закрытия комнаты: прежняя ссылка никого не впустит.
        renewed = is_pending(row, draft.recurrence, "UTC", row.updated_at) and (
            await self._links.room_ended(session, row)
        )
        if draft.wants_room or renewed:
            link = await self._links.open_room(session, row, row.created_by)
            parts = replace(parts, link=link)
        await self._links.rename_room(session, row)
        await self._outbox.add(
            session,
            EventChanged(event_id=row.id, account_id=row.account_id, starts_at=row.starts_at),
        )
        return event_facts(row, parts)

    async def delete(self, account_id: UUID, event_id: UUID) -> None:
        """Cancel the event; its reminders and recurrence cascade."""
        async with self._transactions.begin(TenancyScope(org_id=account_id)) as session:
            row = _owned(await session.get(Event, event_id, with_for_update=True), account_id)
            await self._outbox.add(
                session,
                EventCancelled(event_id=row.id, account_id=account_id, starts_at=row.starts_at),
            )
            await session.delete(row)

    async def _parts(
        self, session: AsyncSession, row: Event, draft: EventDraft, user_id: UUID
    ) -> EventParts:
        """What the draft names beside its own fields, checked under the person's access."""
        category = await account_category(session, row.account_id, draft.category_id)
        link = None
        if draft.linked_type is not None and draft.linked_id is not None:
            target = LinkTarget(draft.linked_type, draft.linked_id, row.created_by)
            viewer = Viewer(user_id=user_id, account_id=row.account_id)
            # Прежняя ссылка остаётся, даже если объект удалён или этому человеку не открыт.
            kept = (row.linked_type, row.linked_id) == (draft.linked_type, draft.linked_id)
            resolve = self._links.find if kept else self._links.required
            link = await resolve(session, viewer, target)
        repeat = None if draft.recurrence is None else recurrence_facts(draft.recurrence)
        return EventParts(category, draft.reminders, repeat, link)


def _owned(row: Event | None, account_id: UUID) -> Event:
    """The event when it belongs to the account; another account's is not found."""
    if row is None or row.account_id != account_id:
        raise AppError("event_not_found", HTTPStatus.NOT_FOUND)
    return row
