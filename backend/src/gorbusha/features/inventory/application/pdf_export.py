"""Server-built PDF catalogues with a bundled Cyrillic font (ADR 0086)."""

from dataclasses import dataclass
from decimal import Decimal
from importlib.resources import as_file, files  # nosemgrep

from fpdf import FPDF

COLUMNS: tuple[tuple[str, int], ...] = (
    ("#", 10),
    ("Товар", 115),
    ("Бренд", 35),
    ("Поставщик", 55),
    ("Страна", 20),
    ("Цена", 35),
)
LINE_HEIGHT = 4.5


@dataclass(frozen=True, slots=True)
class PdfRow:
    """One line of the PDF: what the store sees and what it sells for."""

    name: str
    brand: str
    supplier: str
    country: str
    purchase: Decimal
    markup: Decimal
    sale: Decimal
    stock: int | None
    sku: str


def _money(value: Decimal) -> str:
    return f"{value:,.0f}".replace(",", " ") + " ₽"


def _fit(pdf: FPDF, text: str, width: float) -> str:
    clean = " ".join(text.split())
    while clean and pdf.get_string_width(clean) > width - 3:
        clean = clean[:-1]
    return clean


def _wrap(pdf: FPDF, text: str, width: float) -> list[str]:
    """Split the product name into lines that fit; the name is never cut."""
    clean = " ".join(text.split())
    if not clean:
        return [""]
    limit = width - 3
    lines: list[str] = []
    current = ""
    for word in clean.split(" "):
        candidate = f"{current} {word}".strip()
        if pdf.get_string_width(candidate) <= limit:
            current = candidate
            continue
        if current:
            lines.append(current)
        if pdf.get_string_width(word) <= limit:
            current = word
            continue
        piece = ""
        for char in word:
            if pdf.get_string_width(piece + char) <= limit:
                piece += char
            else:
                if piece:
                    lines.append(piece)
                piece = char
        current = piece
    if current:
        lines.append(current)
    return lines or [""]


def build_catalog_pdf(title: str, rows: list[PdfRow]) -> bytes:
    """An A4 landscape table with every row; the font travels with the backend image."""
    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=10)
    font = files("gorbusha.assets").joinpath("DejaVuSans.ttf")
    with as_file(font) as path:
        pdf.add_font("DejaVu", "", str(path))
    pdf.set_font("DejaVu", size=9)
    pdf.add_page()
    pdf.set_font("DejaVu", size=16)
    pdf.cell(0, 10, title, new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("DejaVu", size=8)
    pdf.set_text_color(110, 110, 110)
    pdf.cell(0, 6, f"Строк: {len(rows)}", new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)
    pdf.set_draw_color(0, 0, 0)
    pdf.ln(2)
    _head(pdf)
    for index, row in enumerate(rows, start=1):
        _line(pdf, row, index)
    return bytes(pdf.output())


def _head(pdf: FPDF) -> None:
    pdf.set_font("DejaVu", size=8)
    pdf.set_fill_color(244, 244, 245)
    pdf.set_text_color(0, 0, 0)
    for label, width in COLUMNS:
        pdf.cell(width, 7, label, border=1, fill=True, align="C")
    pdf.ln()


def _line(pdf: FPDF, row: PdfRow, index: int) -> None:
    pdf.set_font("DejaVu", size=8)
    name_lines = _wrap(pdf, row.name, COLUMNS[1][1])
    height = max(7.0, len(name_lines) * LINE_HEIGHT + 2.5)
    if pdf.get_y() + height > pdf.h - pdf.b_margin:
        pdf.add_page()
        _head(pdf)
    x = pdf.l_margin
    y = pdf.get_y()
    if index % 2 == 0:
        pdf.set_fill_color(250, 250, 250)
    else:
        pdf.set_fill_color(255, 255, 255)
    values = (
        str(index),
        "",
        row.brand,
        row.supplier,
        row.country.strip().upper(),
        _money(row.sale),
    )
    for (label, width), value in zip(COLUMNS, values, strict=True):
        pdf.rect(x, y, width, height, style="DF")
        if label == "Товар":
            for line_index, line in enumerate(name_lines):
                pdf.text(x + 1.5, y + 4.0 + line_index * LINE_HEIGHT, line)
        else:
            pdf.text(x + 1.5, y + height / 2 + 1.5, _fit(pdf, value, width))
        x += width
    pdf.set_xy(pdf.l_margin, y + height)
