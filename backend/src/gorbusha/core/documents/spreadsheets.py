"""Writing other people's words into a spreadsheet without letting them become formulas.

A cell that begins with `=`, `+`, `-` or `@` is a formula to Excel and its relatives. Product and
company names come from price lists and registrations of other parties, and a name such as
`=HYPERLINK(...)` would run on the computer of the person who opens the export (OWASP, "CSV
Injection"). An XLSX cell carries its type, so there the text stays exactly as it was; a CSV cell
has no type, so there it gets the leading apostrophe a spreadsheet reads as "this is text".
"""

import re
from collections.abc import Sequence
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from openpyxl.worksheet.worksheet import Worksheet

FORMULA_STARTS: Final = ("=", "+", "-", "@", "\t", "\r")
# Число или телефон формулой не станут: знак впереди им нужен, апостроф только мешает.
NUMERIC: Final = re.compile(r"[+-]?[\d\s().,-]+")


def csv_text(text: str) -> str:
    """The text as a CSV cell no spreadsheet will calculate."""
    if text.startswith(FORMULA_STARTS) and not NUMERIC.fullmatch(text):
        return f"'{text}"
    return text


def append_row(sheet: Worksheet, values: Sequence[object]) -> None:
    """Add a row whose texts stay texts, also the ones that look like a formula."""
    sheet.append(list(values))
    for column, value in enumerate(values, start=1):
        if isinstance(value, str) and value.startswith("="):
            sheet.cell(row=sheet.max_row, column=column).data_type = "s"
