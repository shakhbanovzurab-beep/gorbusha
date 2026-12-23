"""Other slices' readers of meetings (step 15): `MeetingReader` and `MeetingFindings` give a
viewer exactly what §7 allows, and nobody a deleted meeting, a meeting not kept or a meeting
of an account in identity's deletion window, which a cancellation brings back unchanged.
"""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from psycopg import sql
from sqlalchemy import select, update

from gorbusha.core.events.subscriptions import ReceivedEvent
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.pagination.cursor import InvalidCursorError
from gorbusha.features.identity.contracts import AccountDeletionCancelled, AccountDeletionScheduled
from gorbusha.features.notes.application.import_rows import (
    ImportSource,
    RecordingObject,
    open_import,
)
from gorbusha.features.notes.application.meeting_reader import MeetingsFindings, MeetingsReader
from gorbusha.features.notes.channels.agent_tool_reads import MeetingReads
from gorbusha.features.notes.channels.agent_tools import MeetingId, SearchMeetings
from gorbusha.features.notes.channels.subscriptions import hide_with_account, show_with_account
from gorbusha.features.notes.contracts import MeetingNotFoundError
from gorbusha.features.notes.domain.findings import FindingKind
from gorbusha.features.notes.infrastructure.meeting_records import MEETING_RESOURCE, MeetingRecord
from gorbusha.features.notes.infrastructure.notes_records import SettingsRecord
from gorbusha.features.workspaces.contracts import Viewer
from tests.features.notes.library_bench import MeetingSeed, Notes, library_ports, seed_meeting
from tests.features.notes.meeting_bench import MeetingBench
from tests.features.notes.no_archive import NO_ARCHIVE
from tests.features.notes.test_agent_tools import context
from tests.features.notes.test_library_isolation import meetings, world
from tests.features.notes.test_native_lifecycle import started
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot
from tests.support.access_model import MemberRow, WorkspaceRow, World, readable
from tests.support.isolation import write_world

START = datetime.now(UTC).replace(day=1, hour=1, minute=0, second=0, microsecond=0)
LINES = [(0, 0, "Hello."), (1, 4, "Budget first."), (0, 9, "Agreed."), (1, 15, "Thanks.")]
NOTES = Notes(summary="We agreed the budget.", findings=[("decision", "Budget agreed.")])


def scope(user_id: uuid.UUID) -> TenancyScope:
    return TenancyScope(user_id)


async def read_by(
    db: DatabaseAccess, person: uuid.UUID, meeting_ids: list[uuid.UUID]
) -> set[uuid.UUID]:
    """The meetings the reader names for the person, after checking the batch agrees."""
    reader, viewer = MeetingsReader(db.transactions, library_ports(), NO_ARCHIVE), Viewer(person)
    async with db.transactions.begin(scope(person), read_only=True) as session:
        facts = await reader.facts(session, viewer, meeting_ids)
        checked = await reader.readable(session, viewer, meeting_ids)
    assert set(facts) == checked
    return set(checked)


async def opened_by(db: DatabaseAccess, person: uuid.UUID, meeting_id: uuid.UUID) -> bool:
    """Whether the person reads the meeting's transcript and findings; both or neither."""
    ports = library_ports()
    reader, viewer = MeetingsReader(db.transactions, ports, NO_ARCHIVE), Viewer(person)
    answers = []
    try:
        await reader.transcript(viewer, meeting_id, None, 10)
        answers.append(True)
    except MeetingNotFoundError:
        answers.append(False)
    async with db.transactions.begin(scope(person), read_only=True) as session:
        try:
            await MeetingsFindings(ports).of(session, viewer, meeting_id)
            answers.append(True)
        except MeetingNotFoundError:
            answers.append(False)
    assert answers[0] == answers[1]
    return answers[0]


@pytest.mark.isolation(resource="meeting")
async def test_the_readers_give_each_person_exactly_what_they_may_read(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    canon = await world(run_slot)
    every = meetings(canon)

    for name, person in canon.people.items():
        allowed = readable(canon.world, MEETING_RESOURCE.kind, person)
        assert await read_by(db, person, every) == allowed, name
        opened = {m for m in every if await opened_by(db, person, m)}
        assert opened == allowed, name


async def kept_in_an_account(
    db: DatabaseAccess, run_slot: RunSlot, owner: uuid.UUID, member: uuid.UUID
) -> uuid.UUID:
    """The owner's spoken meeting with notes, kept in the account both belong to."""
    seeded = await seed_meeting(
        db,
        MeetingSeed(owner, started_at=START, lines=LINES, notes=NOTES),
    )
    org_id, owner_seat, member_seat = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    account = World(
        workspaces=[WorkspaceRow(org_id, "active")],
        members=[
            MemberRow(owner_seat, org_id, owner, "owner", "active"),
            MemberRow(member_seat, org_id, member, "member", "active"),
        ],
    )
    connection = run_slot.claimed.connection
    await write_world(connection, MEETING_RESOURCE, account)
    await connection.execute(
        "UPDATE sessions SET org_id = %s, access = 'organization' WHERE id = %s",
        (org_id, seeded.meeting_id),
    )
    for table in ("transcript_segments", "meeting_notes", "meeting_findings"):
        await connection.execute(
            sql.SQL("UPDATE {} SET org_id = %s WHERE session_id = %s").format(
                sql.Identifier(table)
            ),
            (org_id, seeded.meeting_id),
        )
    return seeded.meeting_id


async def deliver(
    db: DatabaseAccess,
    owner: uuid.UUID,
    event: AccountDeletionScheduled | AccountDeletionCancelled,
    at: datetime,
) -> None:
    """One delivery of identity's event, in the person's scope as identity writes it."""
    async with db.transactions.begin(scope(owner)) as session:
        if isinstance(event, AccountDeletionScheduled):
            await hide_with_account(
                session, ReceivedEvent(event, uuid.uuid4(), 1, at, scope(owner))
            )
        else:
            await show_with_account(
                session, ReceivedEvent(event, uuid.uuid4(), 1, at, scope(owner))
            )


async def seen_by(
    db: DatabaseAccess, people: tuple[uuid.UUID, ...], meeting_id: uuid.UUID
) -> list[bool]:
    """Whether every way in agrees for each person: the reader, the transcript, Leo's tools."""
    leo = MeetingReads(db.transactions, library_ports(), NO_ARCHIVE)
    seen = []
    for person in people:
        searched = await leo.search(SearchMeetings(), context(person))
        got = await leo.get(MeetingId(meeting_id=meeting_id), context(person))
        assert searched.output is not None
        ways = {
            meeting_id in await read_by(db, person, [meeting_id]),
            await opened_by(db, person, meeting_id),
            [m.meeting_id for m in searched.output.meetings] == [meeting_id],
            got.error is None,
        }
        assert len(ways) == 1, ways
        seen.append(ways.pop())
    return seen


async def test_a_person_in_their_window_hides_personal_meetings_and_a_cancellation_restores_them(
    db: DatabaseAccess,
) -> None:
    owner = uuid.uuid4()
    seeded = await seed_meeting(db, MeetingSeed(owner, started_at=START, lines=LINES, notes=NOTES))
    meeting_id = seeded.meeting_id
    start = datetime.now(UTC)
    scheduled = AccountDeletionScheduled(user_id=owner, erase_at=start + timedelta(days=7))

    before = await seen_by(db, (owner,), meeting_id)
    await deliver(db, owner, scheduled, start)
    hidden = await seen_by(db, (owner,), meeting_id)
    await deliver(db, owner, AccountDeletionCancelled(user_id=owner), start + timedelta(minutes=2))
    await deliver(db, owner, scheduled, start + timedelta(minutes=1))
    after = await seen_by(db, (owner,), meeting_id)

    assert (before, hidden, after) == ([True], [False], [True])
    page = await MeetingsReader(db.transactions, library_ports(), NO_ARCHIVE).transcript(
        Viewer(owner), meeting_id, None, 10
    )
    assert [line.text for line in page.lines] == [text for _, _, text in LINES]


async def test_an_accounts_meeting_stays_with_the_account_while_its_author_leaves(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    owner, member, stranger = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    meeting_id = await kept_in_an_account(db, run_slot, owner, member)
    start = datetime.now(UTC)

    before = await seen_by(db, (member, stranger), meeting_id)
    await deliver(
        db,
        owner,
        AccountDeletionScheduled(user_id=owner, erase_at=start + timedelta(days=7)),
        start,
    )

    assert before == [True, False]
    assert await seen_by(db, (member, stranger), meeting_id) == before


async def test_a_deleted_meeting_and_one_not_kept_are_read_by_nobody(db: DatabaseAccess) -> None:
    owner = uuid.uuid4()
    ids = [
        (
            await seed_meeting(
                db,
                MeetingSeed(owner, started_at=START, lines=LINES),
            )
        ).meeting_id
        for _ in range(3)
    ]
    kept, unkept, deleted = ids
    async with db.transactions.begin(scope(owner)) as session:
        await session.execute(
            update(MeetingRecord).where(MeetingRecord.id == unkept).values(kept=False)
        )
        await session.execute(
            update(MeetingRecord).where(MeetingRecord.id == deleted).values(deleted_at=START)
        )

    assert await read_by(db, owner, ids) == {kept}
    assert [await opened_by(db, owner, m) for m in ids] == [True, False, False]


async def test_facts_findings_and_transcript_pages_of_a_meeting(db: DatabaseAccess) -> None:
    owner = uuid.uuid4()
    notes = Notes(
        summary="We agreed the budget.",
        findings=[("decision", "Budget agreed."), ("action_item", "Send the estimate.")],
    )
    people = [("Anna Smith", "anna@example.com"), (None, "bob@corp.com")]
    seed = MeetingSeed(
        owner, title="Budget", started_at=START, lines=LINES, participants=people, notes=notes
    )
    meeting_id = (await seed_meeting(db, seed)).meeting_id
    ports, viewer = library_ports(), Viewer(owner)
    reader = MeetingsReader(db.transactions, ports, NO_ARCHIVE)

    pages, texts = 0, list[str]()
    cursor: str | None = None
    while True:
        page = await reader.transcript(viewer, meeting_id, cursor, 3)
        pages, texts = pages + 1, texts + [line.text for line in page.lines]
        if page.next_cursor is None:
            break
        cursor = page.next_cursor
    with pytest.raises(InvalidCursorError):
        await reader.transcript(viewer, meeting_id, "not-a-cursor", 3)
    with pytest.raises(ValueError, match="страница"):
        await reader.transcript(viewer, meeting_id, None, 501)
    async with db.transactions.begin(scope(owner), read_only=True) as session:
        facts = (await reader.facts(session, viewer, [meeting_id, uuid.uuid4()]))[meeting_id]
        listed = await MeetingsFindings(ports).of(session, viewer, meeting_id)
        assert await reader.facts(session, viewer, []) == {}
        assert await reader.readable(session, viewer, []) == frozenset()

    assert (facts.title, facts.user_id, facts.org_id, facts.seconds) == (
        "Budget",
        owner,
        None,
        1800,
    )
    assert facts.summary == "We agreed the budget."
    assert [(p.name, p.email) for p in facts.participants] == people
    assert [(f.kind, f.text) for f in listed] == [
        (FindingKind.DECISION, "Budget agreed."), (FindingKind.ACTION_ITEM, "Send the estimate."),
    ]  # fmt: skip
    assert (pages, texts) == (2, [text for _, _, text in LINES])


async def test_a_meeting_made_while_the_window_runs_is_hidden_with_the_account(
    meeting_bench: MeetingBench,
) -> None:
    person = uuid.uuid4()
    own = TenancyScope(person)
    async with meeting_bench.db.transactions.begin(own) as session:
        session.add(SettingsRecord(user_id=person, account_hidden=True))
    # Запросы, начатые до окна удаления, ещё могут создать встречу.
    live = uuid.UUID(await started(meeting_bench, person))
    recording = RecordingObject(uuid.uuid4(), "transient/import/x", "audio/mpeg", 10, "call.mp3")
    async with meeting_bench.db.transactions.begin(own) as session:
        imported = await open_import(session, person, ImportSource(recording), datetime.now(UTC))
        marks = await session.execute(
            select(MeetingRecord.id, MeetingRecord.account_hidden).where(
                MeetingRecord.user_id == person
            )
        )
        hidden = dict(marks.all())

    assert hidden == {live: True, imported.meeting_id: True}
