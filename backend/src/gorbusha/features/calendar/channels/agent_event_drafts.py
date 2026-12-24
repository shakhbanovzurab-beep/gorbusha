"""How the fields of Leo's calendar tools become the calendar's own draft of an event.

A new event is written from its fields. A change is laid over the event as it is stored, so
what the model did not send stays: the video call's link, the reminders, the recurrence.
"""

from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime
from typing import Final
from uuid import UUID

from pydantic import JsonValue

from gorbusha.core.agent_tools.results import ToolError, ToolErrorCode
from gorbusha.core.kernel.errors import AppError
from gorbusha.features.calendar.channels.agent_event_specs import (
    EventFields,
    RecurrenceFields,
    UpdateEvent,
)
from gorbusha.features.calendar.domain.events import EventDraft, RecurrenceDraft, checked
from gorbusha.features.calendar.domain.recurrence import as_utc

# Поле инструмента, которое нарушило правило календаря: модель исправляет его, а не гадает.
FIELD_OF: Final = {
    "event_title_invalid": "title",
    "event_display_invalid": "display",
    "event_time_invalid": "ends_at",
    "event_color_invalid": "color",
    "event_priority_invalid": "priority",
    "event_reminder_invalid": "reminders",
    "event_link_invalid": "linked_id",
    "event_recurrence_invalid": "recurrence",
}


def new_draft(fields: EventFields) -> EventDraft:
    """The draft of a new event."""
    return EventDraft(
        title=fields.title,
        starts_at=fields.starts_at,
        ends_at=fields.ends_at,
        all_day=fields.all_day,
        description=fields.description,
        display=fields.display,
        color=fields.color,
        category_id=fields.category_id,
        priority=fields.priority,
        reminders=_reminders(fields.reminders),
        recurrence=None if fields.recurrence is None else _repeat(fields.recurrence),
        linked_type=fields.linked_type,
        linked_id=fields.linked_id,
    )


def changed_draft(stored: EventDraft, change: UpdateEvent) -> EventDraft:
    """The stored event with the change laid over it: what is absent stays."""
    clear = frozenset(change.clear or ())
    recurrence = stored.recurrence if change.recurrence is None else _repeat(change.recurrence)
    repeats = recurrence is not None and "recurrence" not in clear
    starts_at, ends_at = _time(stored, change, repeats=repeats)
    linked_type, linked_id = _link(stored, change)
    reminders = stored.reminders if change.reminders is None else _reminders(change.reminders)
    laid_over = EventDraft(
        title=_kept(change.title, stored.title),
        starts_at=starts_at,
        ends_at=ends_at,
        all_day=_kept(change.all_day, stored.all_day),
        description=_kept(change.description, stored.description),
        display=_kept(change.display, stored.display),
        group_id=stored.group_id,
        color=_kept(change.color, stored.color),
        category_id=_kept(change.category_id, stored.category_id),
        priority=_kept(change.priority, stored.priority),
        reminders=reminders,
        recurrence=recurrence,
        linked_type=linked_type,
        linked_id=linked_id,
    )
    return _cleared(laid_over, clear)


def shown_start(stored: EventDraft, change: UpdateEvent) -> datetime:
    """The start of the event, or of the series' turn the change is about."""
    turn = change.occurrence_starts_at
    return as_utc(stored.starts_at if stored.recurrence is None or turn is None else turn)


def refused(draft: EventDraft) -> ToolError | None:
    """The field that breaks the calendar's rules, named for the model."""
    try:
        checked(draft)
    except AppError as invalid:
        return ToolError(
            ToolErrorCode.INVALID_ARGUMENTS, {FIELD_OF.get(invalid.code, "event"): "invalid"}
        )
    return None


def refused_change(stored: EventDraft, change: UpdateEvent) -> ToolError | None:
    """Why the change cannot be proposed: it is empty, unclear or breaks a rule."""
    if not change.model_dump(exclude_none=True, exclude={"event_id", "occurrence_starts_at"}):
        return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"event": "nothing to change"})
    timed = change.starts_at is not None or change.ends_at is not None
    if timed and stored.recurrence is not None and change.occurrence_starts_at is None:
        return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"occurrence_starts_at": "required"})
    return refused(changed_draft(stored, change))


def frozen_change(data: Mapping[str, JsonValue]) -> UpdateEvent:
    """The change a card froze; a card made before changes were partial kept it at the top."""
    kept = data.get("change")
    fields = kept if isinstance(kept, Mapping) else data
    return UpdateEvent.model_validate(
        {name: fields[name] for name in UpdateEvent.model_fields if name in fields}
    )


def _kept[T](sent: T | None, stored: T) -> T:
    """What the model sent, or the stored value when it sent nothing."""
    return stored if sent is None else sent


def _cleared(draft: EventDraft, clear: frozenset[str]) -> EventDraft:
    """The draft without what the person asked to remove."""
    if "link" in clear:
        draft = replace(draft, linked_type=None, linked_id=None)
    return replace(
        draft,
        ends_at=None if "ends_at" in clear else draft.ends_at,
        color=None if "color" in clear else draft.color,
        category_id=None if "category" in clear else draft.category_id,
        reminders=() if "reminders" in clear else draft.reminders,
        recurrence=None if "recurrence" in clear else draft.recurrence,
    )


def _time(
    stored: EventDraft, change: UpdateEvent, *, repeats: bool
) -> tuple[datetime, datetime | None]:
    """The new start and end; a series moves by as much as the turn the person sees."""
    first, shown = as_utc(stored.starts_at), shown_start(stored, change)
    target = shown if change.starts_at is None else as_utc(change.starts_at)
    # Серия, которая больше не повторяется, остаётся на том дне, который видит человек.
    starts_at = first + (target - shown) if repeats else target
    if change.ends_at is not None:
        return starts_at, starts_at + (as_utc(change.ends_at) - target)
    if stored.ends_at is None:
        return starts_at, None
    return starts_at, starts_at + (as_utc(stored.ends_at) - first)


def _link(stored: EventDraft, change: UpdateEvent) -> tuple[str | None, UUID | None]:
    """The object the event points at: the same kind without an id keeps the present one."""
    kind = change.linked_type or stored.linked_type
    if change.linked_id is not None or kind != stored.linked_type:
        return kind, change.linked_id
    return kind, stored.linked_id


def _repeat(fields: RecurrenceFields) -> RecurrenceDraft:
    return RecurrenceDraft(fields.frequency, fields.interval, fields.until, fields.count)


def _reminders(minutes: list[int]) -> tuple[int, ...]:
    return tuple(sorted(set(minutes)))
