"""The read tools of Leo's `files` toolset: the search and the digest (files step 9).

Both act for the person of the tool context's scope, never for an id the model names, and
see exactly what `visible_files` admits. Each names the files it read as the sources of Leo's
answer, in their workspace, and labels their text: the person's own when they uploaded every
file shown, a colleague's otherwise (Leo §7.4). The digest goes through `FileReader`, as every
other slice reads a file: its facts in a short transaction, then at most 16 KiB of a
plain-text file's bytes from the bucket, after that transaction ends.
"""

from typing import Final
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.agent_tools.bindings import ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.documents.extraction import DocumentReader, ExtractionError
from gorbusha.core.documents.formats import FileKind as DocumentKind
from gorbusha.core.documents.formats import sniff
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.errors import ObjectNotFoundError, StorageUnavailableError
from gorbusha.features.files.application.file_reader import FilesReader
from gorbusha.features.files.application.leo_use import leo_folders, own_folders
from gorbusha.features.files.application.visibility import visible_files
from gorbusha.features.files.channels.agent_digest import (
    EXCERPT_CHARS,
    digest,
    digest_text,
    file_source,
    found_file,
    label_of,
)
from gorbusha.features.files.channels.agent_read_models import (
    ExcerptGap,
    FileDigest,
    FoundFiles,
    FoundFolder,
    FoundFolders,
    ListFolders,
    ReadFile,
)
from gorbusha.features.files.channels.agent_search_args import SearchFiles
from gorbusha.features.files.channels.agent_tools import FOLDERS, READ, SEARCH
from gorbusha.features.files.contracts import FileFacts, FileUnreadableError
from gorbusha.features.files.domain.kinds import plain_text
from gorbusha.features.files.infrastructure.file_records import (
    FILE_RESOURCE,
    FileFolderRecord,
    StorageFileRecord,
)
from gorbusha.features.workspaces.contracts import ACCESS_POLICY, Viewer

# Сколько байт текстового файла читает инструмент и сколько символов отдаёт модели.
EXCERPT_BYTES: Final = 16 * 1024
DOCUMENT_BYTES: Final = 10 * 1024**2


class FileReads:
    """The search and the digest over the files the person may read."""

    def __init__(
        self,
        transactions: Transactions,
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
        """Files whose names contain any query term, newest first."""
        user_id = context.scope.user_id
        if user_id is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        files = StorageFileRecord
        query = (
            visible_files(
                self._ports.get(ACCESS_POLICY),
                Viewer(user_id, account_id=context.scope.org_id),
            )
            .where(arguments.matches())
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
            extracted = await self._document(viewer, facts)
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
            head = await self._head(viewer, facts.file_id)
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

    async def _document(self, viewer: Viewer, facts: FileFacts) -> tuple[str, bool] | None:
        """The start of a readable document's text, or None when its bytes are not one."""
        if facts.size_bytes > DOCUMENT_BYTES:
            return None
        try:
            data = await self._bytes(viewer, facts.file_id)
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

    async def _bytes(self, viewer: Viewer, file_id: UUID) -> bytes:
        """The file's bytes, up to the document cap."""
        chunks: list[bytes] = []
        size = 0
        async with self._reader.open(viewer, file_id) as stream:
            async for chunk in stream.chunks(DOCUMENT_BYTES):
                size += len(chunk)
                if size > DOCUMENT_BYTES:
                    raise FileUnreadableError()
                chunks.append(chunk)
        return b"".join(chunks)

    async def _head(self, viewer: Viewer, file_id: UUID) -> bytes:
        """At most `EXCERPT_BYTES` of the file's bytes, through `FileReader`."""
        head = b""
        async with self._reader.open(viewer, file_id) as stream:
            async for chunk in stream.chunks(EXCERPT_BYTES):
                head += chunk
                if len(head) >= EXCERPT_BYTES:
                    break
        return head[:EXCERPT_BYTES]
