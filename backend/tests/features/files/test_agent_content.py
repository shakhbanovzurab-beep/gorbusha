"""Leo's `files.write` tool: a new text file or a replaced one (files step 9)."""

import uuid
from datetime import UTC, datetime, timedelta

from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import PlannedEffect, ToolError, ToolErrorCode
from gorbusha.core.kernel.homes import Home
from gorbusha.features.files.channels.agent_tools import ReadFile, WriteText
from gorbusha.features.files.domain.keys import PersonOwner, file_key
from gorbusha.features.identity.contracts import Principal
from tests.features.files.file_bench import FileBench
from tests.features.files.upload_bench import person


def context(who: Principal) -> ToolContext:
    return ToolContext(who.scope(), uuid.uuid4(), datetime.now(UTC) + timedelta(minutes=1))


async def test_an_uploaded_text_file_is_readable_and_counted(file_bench: FileBench) -> None:
    who = person(Home.RU, uuid.uuid4())
    folder = await file_bench.folders.create(who, "Notes")
    text = "# План\n\n- первый шаг\n- второй шаг\n"
    writes = file_bench.content_writes

    plan = await writes.plan(
        WriteText(name="План.md", content=text, folder_id=folder.id), context(who)
    )
    assert isinstance(plan, PlannedEffect)
    preview = await writes.preview(plan, context(who))
    created = await writes.execute(plan, context(who), f"{uuid.uuid4()}:0")
    assert created.output is not None
    read = await file_bench.reads.read(ReadFile(file_id=created.output.file_id), context(who))

    assert (preview.key, dict(preview.params)) == (
        "agent.files.create_in",
        {"name": "План.md", "folder": "Notes", "content": text},
    )
    assert (created.output.name, created.output.folder_id) == ("План.md", folder.id)
    assert (created.output.size_bytes, created.output.created) == (len(text.encode()), True)
    assert read.output is not None
    assert read.output.excerpt == text
    assert await file_bench.used(who) == len(text.encode())


async def test_a_content_write_replaces_plain_text_only(file_bench: FileBench) -> None:
    who, stranger = person(Home.EU, uuid.uuid4()), person(Home.EU, uuid.uuid4())
    notes = await file_bench.file(who, "Notes.txt", b"old words")
    picture = await file_bench.file(who, "Photo.png", b"png")
    writes = file_bench.content_writes
    new = "new words\nwith a second line"

    plan = await writes.plan(WriteText(file_id=notes.id, content=new), context(who))
    assert isinstance(plan, PlannedEffect)
    preview = await writes.preview(plan, context(who))
    written = await writes.execute(plan, context(who), f"{uuid.uuid4()}:0")
    read = await file_bench.reads.read(ReadFile(file_id=notes.id), context(who))
    binary = await writes.plan(WriteText(file_id=picture.id, content="no"), context(who))
    foreign = await writes.plan(WriteText(file_id=notes.id, content="no"), context(stranger))

    assert (preview.key, dict(preview.params)) == (
        "agent.files.write",
        {"name": "Notes.txt", "content": new},
    )
    assert written.output is not None
    assert (written.output.size_bytes, written.output.created) == (len(new.encode()), False)
    assert read.output is not None
    assert read.output.excerpt == new
    assert isinstance(binary, ToolError)
    assert (binary.code, dict(binary.params)) == (
        ToolErrorCode.FAILED, {"reason": "not_text"},
    )  # fmt: skip
    assert isinstance(foreign, ToolError)
    assert foreign.code is ToolErrorCode.NOT_FOUND


async def test_a_failed_upload_leaves_no_object_and_a_failed_write_restores_text(
    file_bench: FileBench,
) -> None:
    who = person(Home.RU, uuid.uuid4())
    notes = await file_bench.file(who, "Notes.txt", b"old words")
    writes = file_bench.content_writes
    file_bench.uploads.plan.file_manager_gb = 0

    upload = await writes.plan(WriteText(name="New.txt", content="new file"), context(who))
    assert isinstance(upload, PlannedEffect)
    file_id = uuid.UUID(str(upload.data["file_id"]))
    refused_upload = await writes.execute(upload, context(who), f"{uuid.uuid4()}:0")
    key = file_key(PersonOwner(who.user_id), file_id)
    leftover = await file_bench.uploads.storage.objects[who.home].head(key)

    write = await writes.plan(WriteText(file_id=notes.id, content="longer new words"), context(who))
    assert isinstance(write, PlannedEffect)
    refused_write = await writes.execute(write, context(who), f"{uuid.uuid4()}:0")
    read = await file_bench.reads.read(ReadFile(file_id=notes.id), context(who))
    _, files = await file_bench.manager.listing(who)

    assert refused_upload.error is not None
    assert refused_upload.error.code is ToolErrorCode.NOT_ENTITLED
    assert leftover is None
    assert refused_write.error is not None
    assert refused_write.error.code is ToolErrorCode.NOT_ENTITLED
    assert [f.id for f in files] == [notes.id]
    assert read.output is not None
    assert read.output.excerpt == "old words"


async def test_an_upload_name_must_be_text_and_a_folder_must_be_the_person_s(
    file_bench: FileBench,
) -> None:
    who, stranger = person(Home.RU, uuid.uuid4()), person(Home.RU, uuid.uuid4())
    foreign = await file_bench.folders.create(stranger, "Theirs")
    writes = file_bench.content_writes

    binary = await writes.plan(WriteText(name="Book.pdf", content="text"), context(who))
    slash = await writes.plan(WriteText(name="a/b.txt", content="text"), context(who))
    folder = await writes.plan(
        WriteText(name="Note.txt", content="text", folder_id=foreign.id), context(who)
    )

    assert isinstance(binary, ToolError)
    assert (binary.code, dict(binary.params)) == (
        ToolErrorCode.INVALID_ARGUMENTS, {"fields": "name"},
    )  # fmt: skip
    assert isinstance(slash, ToolError)
    assert slash.code is ToolErrorCode.INVALID_ARGUMENTS
    assert isinstance(folder, ToolError)
    assert folder.code is ToolErrorCode.NOT_FOUND
