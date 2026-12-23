"""Leo's `files` toolset (files step 9): reads return only what the person may read; a write
plans one target and executes on it alone, once per item key, with one audit event.
"""

import io
import uuid
from datetime import UTC, datetime, timedelta

from openpyxl import Workbook
from sqlalchemy import func, select

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.provenance import Provenance
from gorbusha.core.agent_tools.results import PlannedEffect, ToolError, ToolErrorCode
from gorbusha.core.agent_tools.sources import SourceKind
from gorbusha.core.events.records import OutboxMessage
from gorbusha.features.files.application.file_edits import FileChanges
from gorbusha.features.files.channels.agent_read_models import ExcerptGap, ListFolders, ReadFile
from gorbusha.features.files.channels.agent_search_args import SearchFiles
from gorbusha.features.files.channels.agent_write_models import DeleteFile, MoveFile, SetLeoUse
from gorbusha.features.files.domain.leo import LeoVia
from gorbusha.features.identity.contracts import Principal
from tests.features.files.file_bench import FileBench
from tests.features.files.test_account_window import account_file
from tests.features.files.upload_bench import person
from tests.harness.run_slot import RunSlot

AUDIT = "agent.action_item.executed"


def context(who: Principal) -> ToolContext:
    return ToolContext(who.scope(), uuid.uuid4(), datetime.now(UTC) + timedelta(minutes=1))


async def audited(bench: FileBench, who: Principal) -> int:
    """How many action items of the person took effect."""
    async with bench.uploads.transactions.begin(who.scope(), read_only=True) as session:
        count = await session.scalar(
            select(func.count())
            .select_from(OutboxMessage)
            .where(OutboxMessage.user_id == who.user_id, OutboxMessage.event_type == AUDIT)
        )
    return count or 0


async def test_the_search_finds_only_readable_files_by_part_of_their_name(
    file_bench: FileBench, run_slot: RunSlot
) -> None:
    owner, member = person(uuid.uuid4()), person(uuid.uuid4())
    shared = await account_file(file_bench, run_slot, owner, member)
    stranger = person(uuid.uuid4())
    budget = await file_bench.file(owner, "Budget 2026.txt", b"q1 " * 10)
    await file_bench.file(owner, "Отчёт 100%.md", b"text")
    await file_bench.file(stranger, "Budget secret.txt", b"no")
    reads = file_bench.reads

    found = (await reads.search(SearchFiles(query="BUDGET"), context(owner))).output
    russian = (await reads.search(SearchFiles(query="Отчёт 100%"), context(owner))).output
    percent = (await reads.search(SearchFiles(query="%"), context(owner))).output
    by_member = (await reads.search(SearchFiles(query="plan"), context(member))).output
    first = (await reads.search(SearchFiles(query="t", limit=1), context(owner))).output
    batch = (await reads.search(SearchFiles(queries=["Budget", "Отчёт"]), context(owner))).output

    assert found is not None
    assert [(f.file_id, f.owned) for f in found.files] == [(budget.id, True)]
    assert russian is not None
    assert [f.name for f in russian.files] == ["Отчёт 100%.md"]
    assert batch is not None
    assert {f.name for f in batch.files} == {"Budget 2026.txt", "Отчёт 100%.md"}
    assert percent is not None
    assert [f.name for f in percent.files] == ["Отчёт 100%.md"]
    assert by_member is not None
    [hit] = by_member.files
    assert (hit.file_id, hit.owned, hit.folder_id, hit.leo) == (shared, False, None, None)
    assert first is not None
    assert (len(first.files), first.more) == (1, True)


async def test_the_digest_quotes_plain_text_only_and_never_a_stranger_s_file(
    file_bench: FileBench,
) -> None:
    who, stranger = person(uuid.uuid4()), person(uuid.uuid4())
    notes = await file_bench.file(who, "Notes.md", "Привет, Leo\n".encode() * 3)
    long = await file_bench.file(who, "Long.txt", b"x" * 20_000)
    report = await file_bench.file(who, "Report.pdf", b"%PDF-1.7")
    reads = file_bench.reads

    quoted = (await reads.read(ReadFile(file_id=notes.id), context(who))).output
    cut = (await reads.read(ReadFile(file_id=long.id), context(who))).output
    pdf = (await reads.read(ReadFile(file_id=report.id), context(who))).output
    foreign = await reads.read(ReadFile(file_id=notes.id), context(stranger))

    assert quoted is not None
    assert (quoted.excerpt, quoted.excerpt_truncated) == ("Привет, Leo\n" * 3, False)
    assert cut is not None
    assert (len(cut.excerpt or ""), cut.excerpt_truncated) == (6_000, True)
    assert pdf is not None
    assert (pdf.excerpt, pdf.no_excerpt) == (None, ExcerptGap.NOT_TEXT)
    assert foreign.error is not None
    assert foreign.error.code is ToolErrorCode.NOT_FOUND


async def test_a_move_executes_on_its_planned_file_alone_and_once_per_key(
    file_bench: FileBench,
) -> None:
    who = person(uuid.uuid4())
    planned_file = await file_bench.file(who, "A.txt", b"a")
    other = await file_bench.file(who, "B.txt", b"b")
    folder = await file_bench.folders.create(who, "Archive")
    writes, key = file_bench.writes, f"{uuid.uuid4()}:0"

    plan = await writes.plan_move(
        MoveFile(file_id=planned_file.id, folder_id=folder.id), context(who)
    )
    assert isinstance(plan, PlannedEffect)
    preview = await writes.preview_move(plan, context(who))
    first = await writes.execute_move(plan, context(who), key)
    again = await writes.execute_move(plan, context(who), key)
    _, files = await file_bench.manager.listing(who)

    assert (preview.key, dict(preview.params)) == (
        "agent.files.move", {"name": "A.txt", "folder": "Archive"},
    )  # fmt: skip
    assert first.output == again.output
    assert {f.id: f.folder_id for f in files} == {planned_file.id: folder.id, other.id: None}
    assert await audited(file_bench, who) == 1


async def test_leo_s_switch_and_a_deletion_go_through_plan_and_refusals_are_typed(
    file_bench: FileBench,
) -> None:
    who, stranger = person(uuid.uuid4()), person(uuid.uuid4())
    notes = await file_bench.file(who, "Notes.txt", b"n" * 100)
    picture = await file_bench.file(who, "Photo.png", b"p")
    writes = file_bench.writes

    foreign = await writes.plan_delete(DeleteFile(file_id=notes.id), context(stranger))
    unreadable = await writes.plan_leo_use(SetLeoUse(file_id=picture.id, use=True), context(who))
    switch = await writes.plan_leo_use(SetLeoUse(file_id=notes.id, use=True), context(who))
    assert isinstance(switch, PlannedEffect)
    file_bench.uploads.plan.knowledge_base_mb = 0
    unlimited = await writes.execute_leo_use(switch, context(who), f"{uuid.uuid4()}:0")
    file_bench.uploads.plan.knowledge_base_mb = 100
    switched = await writes.execute_leo_use(switch, context(who), f"{uuid.uuid4()}:0")
    deletion = await writes.plan_delete(DeleteFile(file_id=notes.id), context(who))
    assert isinstance(deletion, PlannedEffect)
    deleted = await writes.execute_delete(deletion, context(who), f"{uuid.uuid4()}:0")
    _, files = await file_bench.manager.listing(who)

    assert isinstance(foreign, ToolError)
    assert foreign.code is ToolErrorCode.NOT_FOUND
    assert isinstance(unreadable, ToolError)
    assert (unreadable.code, dict(unreadable.params)) == (
        ToolErrorCode.FAILED, {"reason": "leo_unreadable"},
    )  # fmt: skip
    assert unlimited.output is not None
    assert switched.output is not None
    assert switched.output.use is True
    assert deleted.output is not None
    assert [f.id for f in files] == [picture.id]
    assert await file_bench.leo_events(who) == [(notes.id, True)]
    assert await audited(file_bench, who) == 3


async def test_a_folder_switch_by_leo_makes_its_files_used(file_bench: FileBench) -> None:
    who = person(uuid.uuid4())
    folder = await file_bench.folders.create(who, "Research")
    notes = await file_bench.file(who, "Notes.md", b"r")
    await file_bench.manager.update(who, notes.id, FileChanges(move=True, folder_id=folder.id))
    writes = file_bench.writes

    plan = await writes.plan_leo_use(SetLeoUse(folder_id=folder.id, use=True), context(who))
    assert isinstance(plan, PlannedEffect)
    preview = await writes.preview_leo_use(plan, context(who))
    await writes.execute_leo_use(plan, context(who), f"{uuid.uuid4()}:0")
    _, [view] = await file_bench.manager.listing(who)

    assert (preview.key, dict(preview.params)) == (
        "agent.files.leo_use_on", {"target": "folder", "name": "Research"},
    )  # fmt: skip
    assert view.leo is not None
    assert view.leo.via is LeoVia.FOLDER


async def test_a_read_names_its_file_in_its_space_and_labels_whose_text_it_is(
    file_bench: FileBench, run_slot: RunSlot
) -> None:
    owner, member = person(uuid.uuid4()), person(uuid.uuid4())
    shared = await account_file(file_bench, run_slot, owner, member)
    own = await file_bench.file(member, "Mine.txt", b"my words")
    reads = file_bench.reads

    mine = await reads.read(ReadFile(file_id=own.id), context(member))
    found = await reads.search(SearchFiles(query="plan"), context(member))
    by_owner = await reads.search(SearchFiles(query="plan"), context(owner))

    assert [(s.kind, s.id, s.title, s.org_id, s.quote) for s in mine.sources] == [
        (SourceKind.FILE, str(own.id), "Mine.txt", None, "my words")
    ]
    assert mine.provenance is Provenance.FILE_OWN
    # Файл аккаунта назван этим аккаунтом у обоих, а текст чужой лишь тому, кто его не клал.
    [source] = found.sources
    assert (source.id, source.org_id is not None) == (str(shared), True)
    assert found.provenance is Provenance.FILE_FOREIGN
    assert [s.org_id for s in by_owner.sources] == [source.org_id]
    assert by_owner.provenance is Provenance.FILE_OWN


async def test_the_digest_reads_an_office_document_as_text(file_bench: FileBench) -> None:
    who = person(uuid.uuid4())
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.append(["Товар", "Цена"])
    sheet.append(["Ноутбук", 120000])
    stream = io.BytesIO()
    book.save(stream)
    table = await file_bench.file(
        who,
        "Остатки.xlsx",
        stream.getvalue(),
    )

    read = await file_bench.reads.read(ReadFile(file_id=table.id), context(who))

    assert read.output is not None
    assert read.output.no_excerpt is None
    assert read.output.excerpt is not None
    assert "Ноутбук" in read.output.excerpt
    assert "120000" in read.output.excerpt


async def test_folders_are_listed_by_name_for_moves(file_bench: FileBench) -> None:
    who = person(uuid.uuid4())
    research = await file_bench.folders.create(who, "Research")
    await file_bench.folders.create(who, "Archive")

    found = await file_bench.reads.folders(ListFolders(query="res"), context(who))

    assert found.output is not None
    assert [(folder.folder_id, folder.name, folder.leo) for folder in found.output.folders] == [
        (research.id, "Research", False)
    ]
    assert found.output.more is False


async def test_a_spreadsheet_digest_carries_typed_rows_for_a_chart(file_bench: FileBench) -> None:
    who, stranger = person(uuid.uuid4()), person(uuid.uuid4())
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "Продажи"
    sheet.append(["Месяц", "Выручка", "Заказы"])
    sheet.append(["2026-01", 120000, 4])
    sheet.append(["2026-02", 180000, 7])
    data = io.BytesIO()
    book.save(data)
    uploaded = await file_bench.file(who, "Продажи.xlsx", data.getvalue())
    reads = file_bench.reads

    read = (await reads.read(ReadFile(file_id=uploaded.id), context(who))).output
    foreign = await reads.read(ReadFile(file_id=uploaded.id), context(stranger))

    assert read is not None
    assert read.table is not None
    assert (read.table.columns, read.table.truncated) == (
        ["Месяц", "Выручка", "Заказы"],
        False,
    )
    assert read.table.rows[0] == {"Месяц": "2026-01", "Выручка": 120000, "Заказы": 4}
    assert foreign.error is not None
    assert foreign.error.code is ToolErrorCode.NOT_FOUND
