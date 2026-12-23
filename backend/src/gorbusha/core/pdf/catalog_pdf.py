"""Server-built PDF catalogues with a bundled Cyrillic font (ADR 0086)."""

from dataclasses import dataclass
from decimal import Decimal
from importlib.resources import as_file, files  # nosemgrep — ниже Python 3.7 код не работает
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from fpdf import FPDF

PdfField = Literal[
    "sku",
    "name",
    "brand",
    "category",
    "supplier",
    "country",
    "purchase",
    "price",
    "markup",
    "sale",
    "stock",
    "offers_count",
    "updated_at",
]

FIELD_LABELS: dict[PdfField, str] = {
    "sku": "Артикул",
    "name": "Товар",
    "brand": "Бренд",
    "category": "Категория",
    "supplier": "Поставщик",
    "country": "Страна",
    "purchase": "Закупка",
    "price": "Цена",
    "markup": "Наценка",
    "sale": "Продажа",
    "stock": "Остаток",
    "offers_count": "Всего предложений",
    "updated_at": "Обновлено",
}

FIELD_WIDTHS: dict[PdfField, int] = {
    "sku": 22,
    "name": 45,
    "brand": 18,
    "category": 20,
    "supplier": 24,
    "country": 15,
    "purchase": 18,
    "price": 18,
    "markup": 16,
    "sale": 18,
    "stock": 16,
    "offers_count": 34,
    "updated_at": 20,
}

DEFAULT_FIELDS: tuple[PdfField, ...] = ("sku", "name", "brand", "category", "country", "sale")
INDEX_WIDTH = 10
PAGE_WIDTH = 277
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
    category: str = ""
    offers_count: int = 0
    updated_at: str = ""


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


def _columns(fields: list[PdfField]) -> list[tuple[str, str, int]]:
    widths = [(field, FIELD_WIDTHS[field]) for field in fields]
    used = INDEX_WIDTH + sum(width for _, width in widths)
    if "name" in fields:
        extra = max(0, PAGE_WIDTH - used)
        widths = [(field, width + extra if field == "name" else width) for field, width in widths]
    columns = [("#", "#", INDEX_WIDTH)]
    columns.extend((field, FIELD_LABELS[field], width) for field, width in widths)
    return columns


def _value(row: PdfRow, field: str) -> str:
    if field == "price":
        return _money(row.purchase)
    if field in ("purchase", "markup", "sale"):
        return _money(getattr(row, field))
    if field == "stock":
        return "" if row.stock is None else str(row.stock)
    if field == "offers_count":
        return str(row.offers_count)
    if field == "country":
        return row.country.strip().upper()
    return str(getattr(row, field, ""))


def build_catalog_pdf(
    title: str, rows: list[PdfRow], fields: list[PdfField] | None = None
) -> bytes:
    """An A4 landscape table with every row; the font travels with the backend image."""
    from fpdf import FPDF  # noqa: PLC0415 — библиотека грузится с первой выгрузкой

    selected = fields or list(DEFAULT_FIELDS)
    columns = _columns(selected)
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
    _head(pdf, columns)
    for index, row in enumerate(rows, start=1):
        _line(pdf, row, index, columns)
    return bytes(pdf.output())


def _head(pdf: FPDF, columns: list[tuple[str, str, int]]) -> None:
    pdf.set_font("DejaVu", size=8)
    pdf.set_fill_color(244, 244, 245)
    pdf.set_text_color(0, 0, 0)
    wrapped = [_wrap(pdf, label, width) for _, label, width in columns]
    height = max(7.0, max(len(lines) for lines in wrapped) * 3.8 + 2)
    x = pdf.l_margin
    y = pdf.get_y()
    for (_, _, width), lines in zip(columns, wrapped, strict=True):
        pdf.rect(x, y, width, height, style="DF")
        for index, line in enumerate(lines):
            text_x = x + max(1.5, (width - pdf.get_string_width(line)) / 2)
            pdf.text(text_x, y + 3.6 + index * 3.8, line)
        x += width
    pdf.set_xy(pdf.l_margin, y + height)


def _line(pdf: FPDF, row: PdfRow, index: int, columns: list[tuple[str, str, int]]) -> None:
    pdf.set_font("DejaVu", size=8)
    name_width = next((width for field, _, width in columns if field == "name"), 0)
    name_lines = _wrap(pdf, row.name, name_width) if name_width else []
    height = max(7.0, len(name_lines) * LINE_HEIGHT + 2.5) if name_lines else 7.0
    if pdf.get_y() + height > pdf.h - pdf.b_margin:
        pdf.add_page()
        _head(pdf, columns)
    x = pdf.l_margin
    y = pdf.get_y()
    if index % 2 == 0:
        pdf.set_fill_color(250, 250, 250)
    else:
        pdf.set_fill_color(255, 255, 255)
    for field, _, width in columns:
        pdf.rect(x, y, width, height, style="DF")
        if field == "#":
            pdf.text(x + 1.5, y + height / 2 + 1.5, str(index))
        elif field == "name":
            for line_index, line in enumerate(name_lines):
                pdf.text(x + 1.5, y + 4.0 + line_index * LINE_HEIGHT, line)
        else:
            pdf.text(x + 1.5, y + height / 2 + 1.5, _fit(pdf, _value(row, field), width))
        x += width
    pdf.set_xy(pdf.l_margin, y + height)
