"""The first table of a file's text: CSV, TSV or a workbook read as tab-separated sections."""

import csv
import io
import re

from pydantic import JsonValue

INTEGER = re.compile(r"^-?\d+$")
DECIMAL = re.compile(r"^-?\d+[.,]\d+$")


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
