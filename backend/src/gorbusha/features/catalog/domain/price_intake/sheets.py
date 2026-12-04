"""Normalized workbook values shared by every parser of the intake."""

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Final

type CellValue = str | int | float | Decimal | date | datetime | bool | None

# Невидимые пробелы и управляющие маркеры, которые поставщики приносят из 1С и мессенджеров.
INVISIBLE: Final = dict.fromkeys(
    map(
        ord,
        "\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009"
        "\u200a\u200b\u200c\u200d\u202f\u205f\u2060\ufeff",
    ),
    " ",
)


def clean_text(value: str) -> str:
    """Replace invisible spaces and collapse runs of whitespace."""
    return " ".join(value.translate(INVISIBLE).split())


def text_of(value: CellValue) -> str:
    """A cell as display text without invisible characters."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "Да" if value else "Нет"
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else f"{value:g}"
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return clean_text(str(value))


def compact(value: str) -> str:
    """Casefolded text with punctuation removed, for header comparisons."""
    cleaned = clean_text(value).casefold().replace("ё", "е")
    replaced = "".join(char if char.isalnum() else " " for char in cleaned)
    return " ".join(replaced.split())


@dataclass(frozen=True, slots=True)
class RawSheet:
    """One normalized sheet: its name and rows of cells."""

    name: str
    rows: tuple[tuple[CellValue, ...], ...]

    @property
    def width(self) -> int:
        """The widest row of the sheet."""
        return max((len(row) for row in self.rows), default=0)

    def texts(self, row: tuple[CellValue, ...]) -> tuple[str, ...]:
        """The row as display texts."""
        return tuple(text_of(cell) for cell in row)

    def values(self, row: tuple[CellValue, ...]) -> tuple[str, ...]:
        """The non-empty display texts of the row."""
        return tuple(text for text in self.texts(row) if text)

    def filled_rows(self) -> tuple[tuple[int, tuple[CellValue, ...]], ...]:
        """Rows with at least one non-empty cell, numbered from the workbook's first row."""
        return tuple(
            (number, row)
            for number, row in enumerate(self.rows, start=1)
            if any(text_of(cell) for cell in row)
        )


@dataclass(frozen=True, slots=True)
class WorkbookData:
    """One workbook with the file name every row keeps as context."""

    filename: str
    sheets: tuple[RawSheet, ...]
