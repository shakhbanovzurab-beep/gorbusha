"""Reading text price lists: CSV and TSV, plain text and the HTML tables 1C exports."""

import csv
import io
from html.parser import HTMLParser
from typing import Final

from gorbusha.features.catalog.domain.price_intake.sheets import RawSheet, clean_text

SAMPLE: Final = 16_384
DELIMITERS: Final = ",;\t|"
# Кодировки по убыванию вероятности: выгрузки 1С и Excel в России — часто CP1251.
ENCODINGS: Final = ("utf-8-sig", "cp1251")


def decode(data: bytes) -> str:
    """The text of the bytes: a byte-order mark first, then UTF-8, then CP1251."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    for encoding in ENCODINGS:
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def looks_like_html(text: str) -> bool:
    """Whether the text is an HTML page with a table."""
    head = text[:SAMPLE].casefold()
    return "<table" in head or ("<html" in head and "<tr" in text.casefold())


def text_sheets(name: str, text: str) -> tuple[RawSheet, ...]:
    """A delimited table when the text is one, else one sheet of its lines."""
    lines = [line for line in text.splitlines() if line.strip()]
    if not lines:
        return ()
    delimiter = _dialect("\n".join(lines[:200]))
    if delimiter is not None:
        rows = tuple(
            tuple(clean_text(cell) for cell in row)
            for row in csv.reader(io.StringIO("\n".join(lines)), delimiter=delimiter)
        )
        return (RawSheet(name, rows),)
    return (RawSheet(name, tuple((clean_text(line),) for line in lines)),)


def html_sheets(name: str, text: str) -> tuple[RawSheet, ...]:
    """Every table of an HTML page as a sheet; a page without tables as its text lines."""
    parser = _Tables()
    parser.feed(text)
    parser.close()
    tables = [table for table in parser.tables if table]
    if not tables:
        return text_sheets(name, parser.text())
    return tuple(
        RawSheet(name if len(tables) == 1 else f"{name} {index + 1}", tuple(table))
        for index, table in enumerate(tables)
    )


def _dialect(sample: str) -> str | None:
    """The delimiter that splits most lines into two or more cells, the header included.

    A trailing extra cell or an empty one is common in exported lists, so the count of cells
    may differ from line to line; a delimiter that splits fewer than 60% of lines is not one.
    """
    lines = sample.splitlines()[:200]
    best: tuple[int, str] | None = None
    for delimiter in DELIMITERS:
        rows = list(csv.reader(io.StringIO("\n".join(lines)), delimiter=delimiter))
        split = sum(1 for row in rows if len([cell for cell in row if cell.strip()]) >= 2)
        if (
            rows
            and len(rows[0]) >= 2
            and split >= len(rows) * 0.6
            and (best is None or split > best[0])
        ):
            best = (split, delimiter)
    return None if best is None else best[1]


class _Tables(HTMLParser):
    """Collects the cells of every `<table>`; the rest of the page as text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[tuple[str, ...]]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None
        self._depth = 0
        self._loose: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del attrs
        if tag == "table":
            self._depth += 1
            self.tables.append([])
        elif tag == "tr" and self._depth:
            self._row = []
        elif tag in {"td", "th"} and self._row is not None:
            self._cell = []
        elif tag == "br" and self._cell is not None:
            self._cell.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"td", "th"} and self._row is not None and self._cell is not None:
            self._row.append(clean_text("".join(self._cell)))
            self._cell = None
        elif tag == "tr" and self._row is not None and self.tables:
            if any(self._row):
                self.tables[-1].append(tuple(self._row))
            self._row = None
        elif tag == "table" and self._depth:
            self._depth -= 1

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)
        elif not self._depth:
            self._loose.append(data)

    def text(self) -> str:
        """The page's text outside tables."""
        return "\n".join(self._loose)
