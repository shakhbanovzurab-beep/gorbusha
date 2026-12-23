"""An event as the person writes it, and the rules it must keep (G8.5)."""

import re
from dataclasses import dataclass, replace
from datetime import datetime
from http import HTTPStatus
from typing import Final
from uuid import UUID

from gorbusha.core.kernel.errors import AppError
from gorbusha.features.calendar.domain.recurrence import as_utc

MAX_TITLE: Final = 200
COLOR: Final = re.compile(r"^#[0-9A-Fa-f]{6}$")
DISPLAYS: Final = frozenset({"auto", "background"})
PRIORITIES: Final = frozenset({"none", "low", "medium", "high"})
FREQUENCIES: Final = frozenset({"daily", "weekly", "monthly", "yearly"})
MAX_REMINDER_MINUTES: Final = 10_080


@dataclass(frozen=True, slots=True)
class RecurrenceDraft:
    """How the event repeats."""

    frequency: str
    interval: int = 1
    until: datetime | None = None
    count: int | None = None


@dataclass(frozen=True, slots=True)
class EventDraft:
    """An event's fields as a form or Leo sends them."""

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

    @property
    def wants_room(self) -> bool:
        """Whether the event asks for a new video room, opened when it is saved."""
        return self.linked_type == "room" and self.linked_id is None


def checked(draft: EventDraft) -> EventDraft:
    """The draft in UTC, or a refusal naming the field that breaks the calendar's rules."""
    draft = _normalized(draft)
    _check_fields(draft)
    _check_link(draft)
    _check_recurrence(draft.recurrence)
    return draft


def _normalized(draft: EventDraft) -> EventDraft:
    """Every moment in UTC, so a client without an offset cannot break a comparison."""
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
    if (draft.linked_type is None) != (draft.linked_id is None) and not draft.wants_room:
        raise AppError("event_link_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)


def _check_recurrence(recurrence: RecurrenceDraft | None) -> None:
    if recurrence is None:
        return
    if recurrence.frequency not in FREQUENCIES or recurrence.interval < 1:
        raise AppError("event_recurrence_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    if recurrence.count is not None and recurrence.count < 1:
        raise AppError("event_recurrence_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
