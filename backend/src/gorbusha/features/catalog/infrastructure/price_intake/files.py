"""What an uploaded price list is, by its bytes, and its sheets of cells.

Spreadsheets of every Excel and OpenDocument kind are read cell by cell. CSV, TSV and plain
text become a table when their rows share a delimiter, else one line per row. HTML pages
give their tables. PDF, Word, RTF and PowerPoint give their text, one line per row, read by
core's bounded document reader in a child process. A picture or a scan without a text layer
has nothing to read and is refused with its own code.
"""

import asyncio
import zipfile
from io import BytesIO
from pathlib import PurePath
from typing import Final

from gorbusha.core.documents.extraction import DocumentReader, ExtractionError
from gorbusha.core.documents.formats import DocumentFormat, image_type
from gorbusha.core.documents.readers import UnreadableError, checked_zip
from gorbusha.features.catalog.application.price_intake.contracts import WorkbookReadError
from gorbusha.features.catalog.domain.price_intake.sheets import RawSheet, WorkbookData, clean_text
from gorbusha.features.catalog.infrastructure.price_intake.text_files import (
    decode,
    html_sheets,
    looks_like_html,
    text_sheets,
)
from gorbusha.features.catalog.infrastructure.price_intake.workbook import read_spreadsheet

OLE: Final = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
ZIP: Final = b"PK\x03\x04"
# Текста документа достаточно на десятки тысяч строк прайса; больше — не прайс-лист.
TEXT_LIMIT: Final = 4_000_000
SPREADSHEET_PARTS: Final = ("xl/", "content.xml")
DOCUMENT_PARTS: Final = (("word/", DocumentFormat.DOCX), ("ppt/", DocumentFormat.PPTX))


class PriceFileReader:
    """Reads an uploaded price list of any supported format."""

    def __init__(self, documents: DocumentReader) -> None:
        self._documents = documents

    async def read(self, filename: str, data: bytes) -> WorkbookData:
        """The file's sheets; `WorkbookReadError` names a file that has nothing to read."""
        if not data:
            raise WorkbookReadError("empty_file")
        stem = PurePath(filename).stem or filename
        sheets = await self._sheets(stem, data)
        if not any(sheet.filled_rows() for sheet in sheets):
            raise WorkbookReadError("no_text")
        return WorkbookData(filename=filename, sheets=sheets)

    async def _sheets(self, stem: str, data: bytes) -> tuple[RawSheet, ...]:
        if image_type(data) is not None:
            raise WorkbookReadError("image_file")
        if data.startswith(OLE):
            return await asyncio.to_thread(read_spreadsheet, data)
        if data.startswith(ZIP):
            return await self._zipped(stem, data)
        if data.startswith(b"%PDF"):
            return await self._document(stem, DocumentFormat.PDF, data)
        if data.startswith(b"{\\rtf"):
            return await self._document(stem, DocumentFormat.RTF, data)
        if b"\x00" in data[:4096] and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
            raise WorkbookReadError("unsupported_file")
        text = decode(data)
        return html_sheets(stem, text) if looks_like_html(text) else text_sheets(stem, text)

    async def _zipped(self, stem: str, data: bytes) -> tuple[RawSheet, ...]:
        try:
            names = zipfile.ZipFile(BytesIO(data)).namelist()
        except zipfile.BadZipFile as error:
            raise WorkbookReadError("unreadable_file") from error
        if any(name.startswith(SPREADSHEET_PARTS) for name in names):
            try:
                checked_zip(data)
            except UnreadableError as error:
                code = "too_large" if error.code == "too_large" else "unreadable_file"
                raise WorkbookReadError(code) from error
            return await asyncio.to_thread(read_spreadsheet, data)
        for prefix, document in DOCUMENT_PARTS:
            if any(name.startswith(prefix) for name in names):
                return await self._document(stem, document, data)
        raise WorkbookReadError("unsupported_file")

    async def _document(
        self, stem: str, document: DocumentFormat, data: bytes
    ) -> tuple[RawSheet, ...]:
        try:
            extracted = await self._documents.text(document, data, TEXT_LIMIT)
        except ExtractionError as error:
            raise WorkbookReadError("unreadable_file") from error
        lines = [clean_text(line) for line in extracted.text.splitlines()]
        rows = tuple((line,) for line in lines if line)
        return (RawSheet(stem, rows),) if rows else ()
