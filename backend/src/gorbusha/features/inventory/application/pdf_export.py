"""Server-built PDF catalogues with a bundled Cyrillic font (ADR 0086)."""

from dataclasses import dataclass
from decimal import Decimal
from importlib.resources import as_file, files  # nosemgrep: python.lang.compatibility.python37.python37-compatibility-importlib2

from fpdf import FPDF

COLUMNS: tuple[tuple[str, int], ...] = (
    ("Товар", 74),
    ("Бренд", 30),
    ("Поставщик", 45),
    ("Страна", 24),
    ("Закупка", 28),
    ("Наценка", 24),
    ("Продажа", 30),
    ("Остаток", 22),
)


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
    while clean and pdf.get_string_width(clean) > width - 2:
        clean = clean[:-1]
    return clean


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
    pdf.ln(2)
    _head(pdf)
    for index, row in enumerate(rows, start=1):
        if pdf.get_y() > 190:
            pdf.add_page()
            _head(pdf)
        _line(pdf, row, index)
    return bytes(pdf.output())


def _head(pdf: FPDF) -> None:
    pdf.set_fill_color(244, 244, 245)
    for label, width in COLUMNS:
        pdf.cell(width, 7, label, border=1, fill=True, align="C")
    pdf.ln()


def _line(pdf: FPDF, row: PdfRow, index: int) -> None:
    values = (
        row.name,
        row.brand,
        row.supplier,
        row.country,
        _money(row.purchase),
        _money(row.markup),
        _money(row.sale),
        "" if row.stock is None else str(row.stock),
    )
    if index % 2 == 0:
        pdf.set_fill_color(250, 250, 250)
    else:
        pdf.set_fill_color(255, 255, 255)
    for (_, width), value in zip(COLUMNS, values, strict=True):
        pdf.cell(width, 6, _fit(pdf, value, width), border=1, fill=True)
    pdf.ln()
