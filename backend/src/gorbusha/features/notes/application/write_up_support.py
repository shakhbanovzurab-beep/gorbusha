"""Small rules around a meeting's write-up: its summary text, focus, event and desktop guard."""

import unicodedata
from collections import Counter
from typing import Final
from uuid import UUID

from gorbusha.features.notes.contracts.events import NotesReady
from gorbusha.features.notes.domain.findings import Finding, FindingKind
from gorbusha.features.notes.domain.runs import RunSource
from gorbusha.features.notes.domain.templates import SectionKind
from gorbusha.features.notes.domain.write_up import SectionPlan
from gorbusha.features.notes.infrastructure.meeting_records import MeetingRecord
from gorbusha.features.notes.infrastructure.notes_records import NotesRecord
from gorbusha.features.notes.infrastructure.prompts import (
    OWN_FOCUS,
    SUMMARY_FOCUS,
    SummaryAnswer,
)

SUMMARY_MAX: Final = 4_000


def summary_text(answer: SummaryAnswer | None) -> str | None:
    """The summary without control characters, within its bound; None when empty."""
    if answer is None:
        return None
    text = "".join(c for c in answer.summary if c in "\n" or unicodedata.category(c) != "Cc")
    return text.strip()[:SUMMARY_MAX] or None


def focus_of(plan: SectionPlan) -> str:
    """What the summary of this section is about."""
    if plan.title is not None:
        return OWN_FOCUS.replace("<title>", plan.title)
    return SUMMARY_FOCUS.get(plan.heading_code or "", SUMMARY_FOCUS[SectionKind.SUMMARY.value])


def kept_by_person(source: RunSource, notes: NotesRecord | None) -> bool:
    """A desktop recording rewrites only Leo's automatic write-up (MT-D3)."""
    return source is RunSource.RECORDING and notes is not None and not notes.write_up_automatic


def ready(meeting: MeetingRecord, run_id: UUID, findings: list[Finding]) -> NotesReady:
    """The event of the meeting's new notes: its revision and the findings it lists."""
    counts = Counter(finding.kind for finding in findings)
    return NotesReady(
        meeting_id=meeting.id, run_id=run_id, user_id=meeting.user_id, org_id=meeting.org_id,
        revision=meeting.notes_revision, key_points=counts[FindingKind.KEY_POINT],
        decisions=counts[FindingKind.DECISION], action_items=counts[FindingKind.ACTION_ITEM],
        promises=counts[FindingKind.PROMISE], risks=counts[FindingKind.RISK],
        questions=counts[FindingKind.QUESTION],
    )  # fmt: skip
