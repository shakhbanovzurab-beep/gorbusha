"""The read tools of Leo's `files` toolset: the search and the digest (files step 9).

Both act for the person of the tool context's scope, never for an id the model names, and
see exactly what `visible_files` admits. Each names the files it read as the sources of Leo's
answer, in their workspace, and labels their text: the person's own when they uploaded every
file shown, a colleague's otherwise (Leo §7.4). The digest goes through `FileReader`, as every
other slice reads a file: its facts in a short transaction, then at most 16 KiB of a
plain-text file's bytes from the home's bucket, after that transaction ends.
"""

import codecs
import csv
import io
import re
from typing import Final
from uuid import UUID

from pydantic import JsonValue
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.provenance import Provenance
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.sources import QUOTE_MAX, TITLE_MAX, SourceKind, SourceRef
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.documents.extraction import DocumentReader, ExtractionError
from gorbusha.core.documents.formats import FileKind as DocumentKind
from gorbusha.core.documents.formats import sniff
from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.errors import ObjectNotFoundError, StorageUnavailableError
from gorbusha.features.files.application.file_reader import FilesReader
from gorbusha.features.files.application.leo_use import leo_folders, own_folders
from gorbusha.features.files.application.visibility import visible_files
from gorbusha.features.files.channels.agent_tools import (
    FOLDERS,
    READ,
    SEARCH,
    ExcerptGap,
    FileDigest,
    FoundFile,
    FoundFiles,
    FoundFolder,
    FoundFolders,
    ListFolders,
    ReadFile,
    SearchFiles,
    TableRows,
)
from gorbusha.features.files.contracts import FileFacts, FileUnreadableError
from gorbusha.features.files.domain.kinds import kind_of, leo_readable, plain_text
from gorbusha.features.files.domain.leo import leo_use
from gorbusha.features.files.infrastructure.file_records import (
    FILE_RESOURCE,
    FileFolderRecord,
    StorageFileRecord,
)
from gorbusha.features.workspaces.contracts import ACCESS_POLICY, Viewer

# Сколько байт текстового файла читает инструмент и сколько символов отдаёт модели.
EXCERPT_BYTES: Final = 16 * 1024
DOCUMENT_BYTES: Final = 10 * 1024**2
EXCERPT_CHARS: Final = 6_000


class FileReads:
    """The search and the digest over the files the person may read."""

    def __init__(
        self,
        transactions: HomeTransactions,
        services: tuple[PortDirectory, FilesReader, DocumentReader],
    ) -> None:
        self._transactions = transactions
        self._ports, self._reader, self._documents = services

    def bound(
        self,
    ) -> tuple[
        ReadTool[ListFolders, FoundFolders],
        ReadTool[SearchFiles, FoundFiles],
        ReadTool[ReadFile, FileDigest],
    ]:
        """The three read tools."""
        return (
            ReadTool(FOLDERS, self.folders),
            ReadTool(SEARCH, self.search),
            ReadTool(READ, self.read),
        )

    async def folders(
        self, arguments: ListFolders, context: ToolContext
    ) -> ToolResult[FoundFolders]:
        """The person's folders by name, with their ids."""
        user_id = context.scope.user_id
        if user_id is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        query = own_folders(user_id)
        if arguments.query is not None:
            query = query.where(FileFolderRecord.name.icontains(arguments.query, autoescape=True))
        query = query.limit(arguments.limit + 1)
        async with self._transactions.begin(context.scope, read_only=True) as session:
            rows = list(await session.scalars(query))
        return ToolResult(
            FoundFolders(
                folders=[
                    FoundFolder(folder_id=row.id, name=row.name, leo=row.leo)
                    for row in rows[: arguments.limit]
                ],
                more=len(rows) > arguments.limit,
            )
        )

    async def search(self, arguments: SearchFiles, context: ToolContext) -> ToolResult[FoundFiles]:
        """Files whose names contain the query, newest first."""
        user_id = context.scope.user_id
        if user_id is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        files = StorageFileRecord
        query = (
            visible_files(
                self._ports.get(ACCESS_POLICY),
                Viewer(user_id, account_id=context.scope.org_id),
            )
            .where(files.name.icontains(arguments.query, autoescape=True))
            .order_by(files.modified_at.desc(), files.id)
            .limit(arguments.limit + 1)
        )
        async with self._transactions.begin(context.scope, read_only=True) as session:
            found = list(await session.scalars(query))
            in_leo = leo_folders(list(await session.scalars(own_folders(user_id))))
            shown = found[: arguments.limit]
            spaces = await self._spaces(
                session,
                user_id,
                [(r.id, r.user_id, r.org_id) for r in shown],
                context.scope.org_id,
            )
        items = [found_file(r, user_id, in_leo) for r in shown]
        return ToolResult(
            FoundFiles(files=items, more=len(found) > arguments.limit),
            sources=tuple(file_source(r.id, r.name, spaces[r.id]) for r in shown),
            provenance=label_of([r.user_id for r in shown], user_id),
        )

    async def read(self, arguments: ReadFile, context: ToolContext) -> ToolResult[FileDigest]:
        """A readable file's facts and, for plain text, the start of its text."""
        user_id = context.scope.user_id
        if user_id is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        viewer = Viewer(user_id, account_id=context.scope.org_id)
        async with self._transactions.begin(context.scope, read_only=True) as session:
            found = await self._reader.facts(session, viewer, [arguments.file_id])
            facts = found.get(arguments.file_id)
            if facts is None:
                return ToolResult.failed(ToolErrorCode.NOT_FOUND)
            where = (facts.file_id, facts.owner_id, facts.org_id)
            space = (await self._spaces(session, user_id, [where], context.scope.org_id))[
                facts.file_id
            ]
        label = label_of([facts.owner_id], user_id)
        if not plain_text(facts.name):
            extracted = await self._document(context.scope.home, viewer, facts)
            if extracted is None:
                source = file_source(facts.file_id, facts.name, space)
                return ToolResult(
                    digest(facts, None, ExcerptGap.NOT_TEXT), sources=(source,), provenance=label
                )
            excerpt, truncated = extracted
            source = file_source(facts.file_id, facts.name, space, excerpt)
            return ToolResult(
                digest_text(facts, excerpt, truncated=truncated),
                sources=(source,),
                provenance=label,
            )
        try:
            head = await self._head(context.scope.home, viewer, facts.file_id)
        except FileUnreadableError, ObjectNotFoundError:
            return ToolResult.failed(ToolErrorCode.NOT_FOUND)
        read = digest(facts, head, None)
        source = file_source(facts.file_id, facts.name, space, read.excerpt or "")
        return ToolResult(read, sources=(source,), provenance=label)

    async def _spaces(
        self,
        session: AsyncSession,
        user_id: UUID,
        files: list[tuple[UUID, UUID | None, UUID | None]],
        account_id: UUID | None = None,
    ) -> dict[UUID, UUID | None]:
        """Each file's space for Leo: its workspace, or the one a colleague's personal file is
        shared to the person through; None for the person's own."""
        spaces = {file_id: org_id for file_id, _, org_id in files}
        shared = [
            file_id for file_id, owner, org_id in files if org_id is None and owner != user_id
        ]
        if shared:
            policy = self._ports.get(ACCESS_POLICY)
            spaces |= await policy.shared_into(
                session,
                FILE_RESOURCE,
                shared,
                Viewer(user_id, account_id=account_id),
            )
        return spaces

    async def _document(
        self, home: Home, viewer: Viewer, facts: FileFacts
    ) -> tuple[str, bool] | None:
        """The start of a readable document's text, or None when its bytes are not one."""
        if facts.size_bytes > DOCUMENT_BYTES:
            return None
        try:
            data = await self._bytes(home, viewer, facts.file_id)
        except FileUnreadableError, ObjectNotFoundError, StorageUnavailableError:
            return None
        sniffed = sniff(facts.name, data)
        if sniffed.kind is not DocumentKind.DOCUMENT or sniffed.document is None:
            return None
        try:
            read = await self._documents.text(sniffed.document, data, EXCERPT_CHARS)
        except ExtractionError:
            return None
        return read.text[:EXCERPT_CHARS], read.truncated or len(read.text) > EXCERPT_CHARS

    async def _bytes(self, home: Home, viewer: Viewer, file_id: UUID) -> bytes:
        """The file's bytes, up to the document cap."""
        chunks: list[bytes] = []
        size = 0
        async with self._reader.open(home, viewer, file_id) as stream:
            async for chunk in stream.chunks(DOCUMENT_BYTES):
                size += len(chunk)
                if size > DOCUMENT_BYTES:
                    raise FileUnreadableError()
                chunks.append(chunk)
        return b"".join(chunks)

    async def _head(self, home: Home, viewer: Viewer, file_id: UUID) -> bytes:
        """At most `EXCERPT_BYTES` of the file's bytes, through `FileReader`."""
        head = b""
        async with self._reader.open(home, viewer, file_id) as stream:
            async for chunk in stream.chunks(EXCERPT_BYTES):
                head += chunk
                if len(head) >= EXCERPT_BYTES:
                    break
        return head[:EXCERPT_BYTES]


TABLE_CHARS: Final = 120_000
TABLE_ROWS: Final = 50
TABLE_SUFFIXES: Final = (".csv", ".tsv", ".xlsx")
INTEGER = re.compile(r"^-?\d+$")
DECIMAL = re.compile(r"^-?\d+[.,]\d+$")


def table_of(name: str, text: str, *, truncated: bool) -> TableRows | None:
    """The first table of a CSV or workbook, or None for another file or no table."""
    if not name.lower().endswith(TABLE_SUFFIXES):
        return None
    columns, rows, _, more = table_rows(text, None, TABLE_ROWS, text_truncated=truncated)
    if not columns:
        return None
    return TableRows(columns=columns, rows=rows, truncated=more)


def table_rows(
    text: str, wanted: str | None, max_rows: int, *, text_truncated: bool
) -> tuple[list[str], list[dict[str, JsonValue]], str | None, bool]:
    """A table from tab-separated or CSV text; a workbook's sections start with `# Sheet`."""
    for sheet, lines in _sections(text):
        if wanted is not None and (sheet or "").casefold() != wanted.casefold():
            continue
        parsed = _parse(lines, max_rows)
        if parsed is None:
            if wanted is not None:
                return [], [], sheet, False
            continue
        columns, rows, truncated = parsed
        return columns, rows, sheet, truncated or text_truncated
    return [], [], None, False


def _sections(text: str) -> list[tuple[str | None, list[str]]]:
    """Workbook sections by their `# Sheet` line; one unnamed section for a flat file."""
    sections: list[tuple[str | None, list[str]]] = []
    name: str | None = None
    lines: list[str] = []
    for line in text.splitlines():
        if line.startswith("# "):
            if lines or name is not None:
                sections.append((name, lines))
            name, lines = line[2:].strip(), []
        else:
            lines.append(line)
    if lines or name is not None:
        sections.append((name, lines))
    return sections


def _parse(
    lines: list[str], max_rows: int
) -> tuple[list[str], list[dict[str, JsonValue]], bool] | None:
    """The header and typed rows of one section, or None when it has no table."""
    content = [line for line in lines if line.strip()]
    if len(content) < 2:
        return None
    delimiter = _delimiter(content[0])
    reader = csv.reader(io.StringIO("\n".join(content)), delimiter=delimiter)
    header = next(reader, None)
    if header is None:
        return None
    columns = _names(header)
    rows: list[dict[str, JsonValue]] = []
    more = False
    for cells in reader:
        if not any(cell.strip() for cell in cells):
            continue
        if len(rows) >= max_rows:
            more = True
            break
        rows.append(
            {
                name: _cell(cells[index] if index < len(cells) else "")
                for index, name in enumerate(columns)
            }
        )
    return columns, rows, more


def _delimiter(line: str) -> str:
    """The separator with the most occurrences on the header line."""
    scores = {
        ",": line.count(","),
        ";": line.count(";"),
        "\t": line.count("\t"),
    }
    return max(scores, key=lambda key: scores[key])


def _names(header: list[str]) -> list[str]:
    """Unique, non-empty headers; an unnamed column is column_N."""
    names: list[str] = []
    seen: dict[str, int] = {}
    for index, raw in enumerate(header):
        name = raw.strip().lstrip("\ufeff") or f"column_{index + 1}"
        count = seen.get(name, 0) + 1
        seen[name] = count
        names.append(name if count == 1 else f"{name}_{count}")
    return names


def _cell(raw: str) -> JsonValue:
    """A cell as a number when it is one, null when empty, otherwise its text."""
    value = raw.strip()
    if value == "":
        return None
    if INTEGER.fullmatch(value):
        return int(value)
    if DECIMAL.fullmatch(value):
        return float(value.replace(",", "."))
    return value


def file_source(file_id: UUID, name: str, org_id: UUID | None, quote: str = "") -> SourceRef:
    """A file as a source of Leo's answer, in its workspace, with the start of its text."""
    return SourceRef(
        kind=SourceKind.FILE, id=str(file_id), title=name[:TITLE_MAX], org_id=org_id,
        quote=quote[:QUOTE_MAX],
    )  # fmt: skip


def label_of(owners: list[UUID | None], user_id: UUID) -> Provenance:
    """The label of the files' text: the person's own when they uploaded all of it."""
    return Provenance.FILE_OWN if owners and set(owners) == {user_id} else Provenance.FILE_FOREIGN


def found_file(record: StorageFileRecord, user_id: UUID, in_leo: frozenset[UUID]) -> FoundFile:
    """A search hit; the folder and Leo's use only for the person's own file."""
    owned = record.user_id == user_id and record.org_id is None
    via = leo_use(
        readable=leo_readable(record.name, record.size_bytes),
        own=record.leo_on,
        folder=record.folder_id is not None and record.folder_id in in_leo,
        held=record.leo_held,
    )
    return FoundFile(
        file_id=record.id, name=record.name, kind=kind_of(record.name),
        size_bytes=record.size_bytes, modified_at=record.modified_at, owned=owned,
        folder_id=record.folder_id if owned else None, leo=via if owned else None,
    )  # fmt: skip


def digest_text(facts: FileFacts, excerpt: str, *, truncated: bool) -> FileDigest:
    """A document's digest from extracted text."""
    return FileDigest(
        file_id=facts.file_id, name=facts.name, kind=facts.kind,
        content_type=facts.content_type, size_bytes=facts.size_bytes,
        leo_readable=facts.leo_readable, excerpt=excerpt,
        excerpt_truncated=truncated, no_excerpt=None,
        table=table_of(facts.name, excerpt, truncated=truncated),
    )  # fmt: skip


def digest(facts: FileFacts, head: bytes | None, gap: ExcerptGap | None) -> FileDigest:
    """The digest of a file from its facts and the first bytes read, if any."""
    excerpt, truncated = None, False
    if head is not None:
        # Неполный последний символ отбрасывается, а не превращается в замену.
        text = codecs.getincrementaldecoder("utf-8")(errors="replace").decode(head, final=False)
        excerpt = text[:EXCERPT_CHARS]
        truncated = facts.size_bytes > len(head) or len(text) > EXCERPT_CHARS
    return FileDigest(
        file_id=facts.file_id, name=facts.name, kind=facts.kind,
        content_type=facts.content_type, size_bytes=facts.size_bytes,
        leo_readable=facts.leo_readable, excerpt=excerpt, excerpt_truncated=truncated,
        no_excerpt=gap, table=table_of(facts.name, excerpt or "", truncated=truncated),
    )  # fmt: skip
