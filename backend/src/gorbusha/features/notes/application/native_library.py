"""The native library (plan step 12, MT-D1, MT-D12): what the shipped clients read and write.

`GET /v1/me/sessions` lists the person's own meetings, newest first, narrowed by an exact
status and a search in the title, and only the newest 200 that match — an `offset` past
them answers nothing, so no offset reads deep. `full` reads a meeting the person may read
with all its lines, its speakers and its map; the note reads the person's own notes (empty
before they write any), Leo's write-up with the findings it lists, and where each line
starts. The person's language and name word what the clients show.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Final
from uuid import UUID

from sqlalchemy import select

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER, AccountProfile, Principal
from gorbusha.features.notes.application.stored_findings import findings_of
from gorbusha.features.notes.application.visibility import meeting_for
from gorbusha.features.notes.domain.findings import Finding
from gorbusha.features.notes.domain.reading import map_rows
from gorbusha.features.notes.domain.transcript_archive import TranscriptLine, spoken_order
from gorbusha.features.notes.infrastructure.meeting_records import (
    MeetingRecord,
    SpeakerRecord,
    TranscriptLineRecord,
)
from gorbusha.features.notes.infrastructure.notes_records import NotesRecord
from gorbusha.features.notes.infrastructure.own_notes_records import OwnNotesRecord
from gorbusha.features.notes.infrastructure.transcript_archive import TranscriptArchive
from gorbusha.features.workspaces.contracts import ACCESS_POLICY

NEWEST: Final = 200
Lines = TranscriptLineRecord


@dataclass(frozen=True, slots=True)
class NativeRow:
    """A meeting of the list and how many nodes its map has."""

    meeting: MeetingRecord
    map_nodes: int


@dataclass(frozen=True, slots=True)
class NativeMeeting:
    """A meeting with its lines, its speakers' roles and names, its map and its reader."""

    meeting: MeetingRecord
    lines: Sequence[TranscriptLine]
    roles: dict[int, str]
    speaker_names: dict[int, str]
    map: dict[str, Any] | None
    reader: AccountProfile | None


@dataclass(frozen=True, slots=True)
class NativeNote:
    """The person's notes on a meeting, Leo's write-up and its findings, and line starts."""

    meeting: MeetingRecord
    own: OwnNotesRecord | None
    notes: NotesRecord | None
    findings: dict[UUID, Finding]
    starts: list[tuple[int, int]]
    language: str | None


def searched(text: str) -> str:
    """A `LIKE` pattern finding the text anywhere, its wildcards taken literally."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class NativeLibrary:
    """Reads the person's meetings for the shipped clients."""

    def __init__(
        self, transactions: Transactions, ports: PortDirectory, archive: TranscriptArchive
    ) -> None:
        self._transactions = transactions
        self._ports = ports
        self._archive = archive

    async def rows(
        self, principal: Principal, filters: tuple[str | None, str | None], page: tuple[int, int]
    ) -> list[NativeRow]:
        """A page of the person's newest 200 meetings matching the filters."""
        (status, text), (limit, offset) = filters, page
        size = min(limit, NEWEST - offset)
        if size <= 0:
            return []
        statement = select(MeetingRecord).where(
            MeetingRecord.user_id == principal.user_id, MeetingRecord.deleted_at.is_(None)
        )
        if status:
            statement = statement.where(MeetingRecord.status == status)
        if text:
            statement = statement.where(MeetingRecord.title.ilike(searched(text), escape="\\"))
        statement = (
            statement.order_by(MeetingRecord.started_at.desc(), MeetingRecord.id.desc())
            .offset(offset)
            .limit(size)
        )
        async with self._transactions.begin(principal.scope(), read_only=True) as session:
            meetings = list((await session.scalars(statement)).all())
            maps = await session.execute(
                select(NotesRecord.session_id, NotesRecord.map).where(
                    NotesRecord.session_id.in_([m.id for m in meetings])
                )
            )
            nodes = {meeting_id: len(map_rows(tree)) if tree else 0 for meeting_id, tree in maps}
        return [NativeRow(meeting, nodes.get(meeting.id, 0)) for meeting in meetings]

    async def full(self, principal: Principal, meeting_id: UUID) -> NativeMeeting:
        """A meeting the person may read, with every line; `meeting_not_found` otherwise."""
        policy = self._ports.get(ACCESS_POLICY)
        async with self._transactions.begin(principal.scope(), read_only=True) as session:
            meeting, _ = await meeting_for(session, policy, principal.user_id, meeting_id)
            lines: Sequence[TranscriptLine] = ()
            if meeting.transcript_archive_key is None:
                found = await session.scalars(
                    select(Lines)
                    .where(
                        Lines.session_id == meeting.id,
                        Lines.meeting_started_at == meeting.started_at,
                    )
                    .order_by(Lines.start_ms, Lines.seq)
                )
                lines = found.all()
            role_rows = (
                await session.execute(
                    select(SpeakerRecord.idx, SpeakerRecord.role, SpeakerRecord.name).where(
                        SpeakerRecord.session_id == meeting.id
                    )
                )
            ).all()
            tree = await session.scalar(
                select(NotesRecord.map).where(NotesRecord.session_id == meeting.id)
            )
            reader = await self._ports.get(ACCOUNT_PROFILE_READER).profile(
                session, principal.user_id
            )
            speakers = {idx: role for idx, role, _ in role_rows}
            speaker_names = {idx: name for idx, _, name in role_rows if name}
        if meeting.transcript_archive_key is not None:
            archived = await self._archive.lines(meeting.transcript_archive_key)
            lines = spoken_order(archived)
        return NativeMeeting(meeting, lines, speakers, speaker_names, tree, reader)

    async def note(self, principal: Principal, meeting_id: UUID) -> NativeNote:
        """The person's own notes and Leo's write-up of a meeting they may read."""
        policy = self._ports.get(ACCESS_POLICY)
        async with self._transactions.begin(principal.scope(), read_only=True) as session:
            meeting, _ = await meeting_for(session, policy, principal.user_id, meeting_id)
            own = await session.scalar(
                select(OwnNotesRecord).where(
                    OwnNotesRecord.session_id == meeting.id,
                    OwnNotesRecord.user_id == principal.user_id,
                )
            )
            notes = await session.get(NotesRecord, meeting.id)
            run = notes.findings_run_id if notes is not None else None
            findings = dict(await findings_of(session, meeting.id, run))
            starts: list[tuple[int, int]] = []
            if meeting.transcript_archive_key is None:
                found = await session.execute(
                    select(Lines.seq, Lines.start_ms)
                    .where(
                        Lines.session_id == meeting.id,
                        Lines.meeting_started_at == meeting.started_at,
                    )
                    .order_by(Lines.start_ms, Lines.seq)
                )
                starts = [(seq, start) for seq, start in found]
            reader = await self._ports.get(ACCOUNT_PROFILE_READER).profile(
                session, principal.user_id
            )
            language = reader.language if reader is not None else None
        if meeting.transcript_archive_key is not None:
            archived = await self._archive.lines(meeting.transcript_archive_key)
            starts = [(line.seq, line.start_ms) for line in spoken_order(archived)]
        return NativeNote(meeting, own, notes, findings, starts, language)
