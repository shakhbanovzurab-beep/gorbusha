"""Branded invoice value types and drawing primitives shared by orders and sales."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Literal

from fpdf import FPDF

Color = tuple[int, int, int]
Align = Literal["left", "center", "right"]
INK: Color = (10, 10, 10)
MUTED: Color = (110, 110, 110)
DETAIL: Color = (62, 62, 62)
BORDER: Color = (220, 220, 222)
CARD: Color = (246, 246, 247)
STRIPE: Color = (250, 250, 251)
WHITE: Color = (255, 255, 255)
ACCENT: Color = (194, 65, 12)
MARGIN = 14.0
HEADER = 32.0
CONTENT_Y = 40.0
BOTTOM = 19.0
TABLE_WIDTH = 182.0


@dataclass(frozen=True, slots=True)
class InvoiceParty:
    """One party of an invoice: its role, name and contact details."""

    label: str
    name: str
    details: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class InvoiceLine:
    """One invoice line with its calculated total."""

    sku: str
    name: str
    quantity: int
    price: Decimal
    total: Decimal


@dataclass(frozen=True, slots=True)
class InvoiceDocument:
    """Everything a branded invoice PDF renders."""

    number: str
    issued_at: datetime
    seller: InvoiceParty
    buyer: InvoiceParty
    lines: tuple[InvoiceLine, ...]
    total: Decimal
    title: str = "НАКЛАДНАЯ"
    meta: tuple[tuple[str, str], ...] = ()
    note: str = ""
    signatures: tuple[tuple[str, str], ...] = ()


COLUMNS: tuple[tuple[str, float, Align], ...] = (
    ("№", 8.0, "center"),
    ("Артикул", 26.0, "left"),
    ("Наименование", 85.0, "left"),
    ("Кол-во", 13.0, "right"),
    ("Цена", 23.0, "right"),
    ("Сумма", 27.0, "right"),
)


def money(value: Decimal) -> str:
    """Rubles with two decimals and separated thousands: 1 234,50 ₽."""
    text = f"{value:,.2f}".replace(",", " ").replace(".", ",")
    return f"{text} ₽"


def fit(pdf: FPDF, text: str, width: float) -> str:
    """Single-line text trimmed to the column width."""
    clean = " ".join(text.split())
    while clean and pdf.get_string_width(clean) > width:
        clean = clean[:-1].rstrip()
    return clean


def wrap(pdf: FPDF, text: str, width: float) -> list[str]:
    """Word-wrapped text that always stays within the given width."""
    clean = " ".join(text.split())
    if not clean:
        return []
    lines: list[str] = []
    current = ""
    for word in clean.split(" "):
        candidate = f"{current} {word}".strip()
        if pdf.get_string_width(candidate) <= width:
            current = candidate
            continue
        if current:
            lines.append(current)
        if pdf.get_string_width(word) <= width:
            current = word
            continue
        piece = ""
        for char in word:
            if pdf.get_string_width(piece + char) > width and piece:
                lines.append(piece)
                piece = char
            else:
                piece += char
        current = piece
    if current:
        lines.append(current)
    return lines or [""]


def draw_lines(pdf: FPDF, x: float, y: float, lines: Sequence[str], step: float) -> float:
    for index, line in enumerate(lines):
        pdf.text(x, y + index * step, line)
    return y + len(lines) * step
