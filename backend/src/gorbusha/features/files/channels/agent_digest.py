"""A file as Leo reads it: a search hit, a digest with the start of its text, a source."""

import codecs
from typing import Final
from uuid import UUID

from gorbusha.core.agent_tools.provenance import Provenance
from gorbusha.core.agent_tools.sources import QUOTE_MAX, TITLE_MAX, SourceKind, SourceRef
from gorbusha.features.files.channels.agent_read_models import (
    ExcerptGap,
    FileDigest,
    FoundFile,
    TableRows,
)
from gorbusha.features.files.contracts import FileFacts
from gorbusha.features.files.domain.kinds import kind_of, leo_readable
from gorbusha.features.files.domain.leo import leo_use
from gorbusha.features.files.domain.tables import table_rows
from gorbusha.features.files.infrastructure.file_records import StorageFileRecord

EXCERPT_CHARS: Final = 6_000

TABLE_ROWS: Final = 50
TABLE_SUFFIXES: Final = (".csv", ".tsv", ".xlsx")


def table_of(name: str, text: str, *, truncated: bool) -> TableRows | None:
    """The first table of a CSV or workbook, or None for another file or no table."""
    if not name.lower().endswith(TABLE_SUFFIXES):
        return None
    columns, rows, _, more = table_rows(text, None, TABLE_ROWS, text_truncated=truncated)
    if not columns:
        return None
    return TableRows(columns=columns, rows=rows, truncated=more)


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
