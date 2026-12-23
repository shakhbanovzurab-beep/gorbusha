"""Leo's `files` toolset: what the model may call over the person's files (files step 9).

Three reads and five writes (Leo §8.1). The reads see what the person may read — their own
files and those shared with them in a workspace — through `visible_files`; a file's name
and text are the user's or a colleague's words, returned as data. Each write names one
target, frozen when the action is proposed, and acts on the person's own files only:
Leo's switch on a file or a folder, a move, a rename, a deletion (hidden for 7 days, then
gone), and the text of a new or an existing plain-text file.
"""

from datetime import timedelta
from typing import Final

from gorbusha.core.agent_tools.provenance import Provenance
from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.features.files.channels import agent_previews as words
from gorbusha.features.files.channels.agent_read_models import (
    FileDigest,
    FoundFiles,
    FoundFolders,
    ListFolders,
    ReadFile,
)
from gorbusha.features.files.channels.agent_search_args import SearchFiles
from gorbusha.features.files.channels.agent_write_models import (
    DeletedFile,
    DeleteFile,
    FileMoved,
    FileRenamed,
    LeoUseSet,
    MoveFile,
    RenameFile,
    SetLeoUse,
    TextFile,
    WriteText,
)

# Клиентский домен запросов кабинета, который перечитывается после записи.
FILES_DOMAIN: Final = ("files",)


FOLDERS: Final = ToolSpec(
    name="files.folders",
    toolset="files",
    description=(
        "List the user's folders by name, with their ids. Use a folder id with files.move or"
        " files.set_leo_use."
    ),
    input=ListFolders,
    output=FoundFolders,
    effect=ToolEffect.READ,
    timeout=timedelta(seconds=5),
)
SEARCH: Final = ToolSpec(
    name="files.search",
    toolset="files",
    description=(
        "Find files the user may read by part of the name. Use query for one fragment, or "
        "queries for several fragments or extensions in one call; results are merged. Use it "
        "before reading, moving or deleting a file."
    ),
    input=SearchFiles,
    output=FoundFiles,
    effect=ToolEffect.READ,
    result_budget=1_500,
    timeout=timedelta(seconds=5),
    # Имя файла коллеги — чужой текст; результат из одних своих файлов сужает метку до file:own.
    provenance=Provenance.FILE_FOREIGN,
    step_detail="query",
)
READ: Final = ToolSpec(
    name="files.read",
    toolset="files",
    description=(
        "Read a file's facts and the start of its text (text, office or PDF). A CSV or "
        "spreadsheet also returns its first table as typed rows for analytics.chart."
    ),
    input=ReadFile,
    output=FileDigest,
    effect=ToolEffect.READ,
    result_budget=2_500,
    timeout=timedelta(seconds=15),
    provenance=Provenance.FILE_FOREIGN,
)
SET_LEO_USE: Final = ToolSpec(
    name="files.set_leo_use",
    toolset="files",
    description=(
        "Let Leo use one of the user's files or folders as knowledge, or stop. The user's "
        "plan limits the bytes Leo uses."
    ),
    input=SetLeoUse,
    output=LeoUseSet,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.REVERSIBLE,
    invalidates=FILES_DOMAIN,
    previews=(words.LEO_USE_ON, words.LEO_USE_OFF),
)
MOVE: Final = ToolSpec(
    name="files.move",
    toolset="files",
    description=("Move one of the user's files into one of their folders or to the root."),
    input=MoveFile,
    output=FileMoved,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.REVERSIBLE,
    invalidates=FILES_DOMAIN,
    previews=(words.MOVE, words.MOVE_TO_ROOT),
)
RENAME: Final = ToolSpec(
    name="files.rename",
    toolset="files",
    description="Rename one of the user's own files.",
    input=RenameFile,
    output=FileRenamed,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.REVERSIBLE,
    invalidates=FILES_DOMAIN,
    previews=(words.RENAME,),
)
DELETE: Final = ToolSpec(
    name="files.delete",
    toolset="files",
    description=(
        "Delete one of the user's files. It leaves their files and every workspace at once and "
        "cannot be undone by the user. The user approves the deletion first."
    ),
    input=DeleteFile,
    output=DeletedFile,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.IRREVERSIBLE,
    invalidates=FILES_DOMAIN,
    previews=(words.DELETE,),
)
WRITE: Final = ToolSpec(
    name="files.write",
    toolset="files",
    description=(
        "Write text in the user's files: create a new .txt, .md, .csv or .json file by name "
        "(at the root or in one of their folders), or replace the text of an existing "
        "plain-text file by file_id. Read an existing file first; its old text is not kept. "
        "The user approves the name or file and the text first. It cannot carry binary content."
    ),
    input=WriteText,
    output=TextFile,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.IRREVERSIBLE,
    invalidates=FILES_DOMAIN,
    previews=(words.CREATE, words.CREATE_IN, words.WRITE),
    result_budget=800,
)
FILES_TOOLS: Final = (
    FOLDERS,
    SEARCH,
    READ,
    SET_LEO_USE,
    MOVE,
    RENAME,
    DELETE,
    WRITE,
)
