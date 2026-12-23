"""Server-rendered branded invoice PDFs shared by the orders and sales slices."""

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from importlib.resources import as_file, files  # nosemgrep — ниже Python 3.7 код не работает

from fpdf import FPDF

from gorbusha.core.pdf.invoice import (
    BORDER,
    BOTTOM,
    COLUMNS,
    CONTENT_Y,
    DETAIL,
    INK,
    MARGIN,
    MUTED,
    TABLE_WIDTH,
    Color,
    InvoiceDocument,
    InvoiceParty,
    draw_lines,
    fit,
    money,
    wrap,
)


class _InvoicePdf(FPDF):
    def __init__(self, number: str) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self.invoice_number = number
        self.set_margins(MARGIN, MARGIN, MARGIN)
        self.set_auto_page_break(auto=True, margin=BOTTOM)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_draw_color(*BORDER)
        self.line(MARGIN, self.get_y(), self.w - MARGIN, self.get_y())
        self.set_font("DejaVu", "", 7)
        self.set_text_color(*MUTED)
        self.cell(
            0, 5, f"Gorbusha · Накладная {self.invoice_number} · стр. {self.page_no()}", align="C"
        )


@contextmanager
def _assets() -> Iterator[tuple[str, str, str, str]]:
    with ExitStack() as stack:
        regular = stack.enter_context(as_file(files("gorbusha.assets").joinpath("DejaVuSans.ttf")))
        bold = stack.enter_context(
            as_file(files("gorbusha.assets").joinpath("DejaVuSans-Bold.ttf"))
        )
        brand = stack.enter_context(
            as_file(files("gorbusha.assets").joinpath("BebasNeue-Regular.ttf"))
        )
        logo = stack.enter_context(as_file(files("gorbusha.assets").joinpath("gorbusha-mark.png")))
        yield str(regular), str(bold), str(brand), str(logo)


def build_invoice_pdf(document: InvoiceDocument) -> bytes:
    """Render one A4 portrait invoice with the bundled brand mark and fonts."""
    with _assets() as (regular, bold, brand, logo):
        pdf = _InvoicePdf(document.number)
        pdf.add_font("DejaVu", "", regular)
        pdf.add_font("DejaVu", "B", bold)
        pdf.add_font("Bebas", "", brand)
        pdf.add_page()
        _Renderer(pdf, document, logo).render()
        return bytes(pdf.output())


class _Renderer:
    def __init__(self, pdf: _InvoicePdf, document: InvoiceDocument, logo: str) -> None:
        self.pdf = pdf
        self.document = document
        self.logo = logo

    def render(self) -> None:
        self._header()
        y = self._parties(CONTENT_Y)
        y = self._meta(y + 5)
        y = self._table(y + 6 if self.document.meta else y + 3)
        y = self._total(y + 2)
        y = self._note(y + 5)
        self._signatures(y + 9)

    def _page(self) -> float:
        self.pdf.add_page()
        self._header()
        return CONTENT_Y

    def _font(self, style: str, size: float, color: Color, family: str = "DejaVu") -> None:
        self.pdf.set_font(family, style, size)
        self.pdf.set_text_color(*color)

    def _header(self) -> None:
        pdf, doc = self.pdf, self.document
        pdf.image(self.logo, x=MARGIN, y=10, w=6.5, h=6.5)
        self._font("", 15, INK, family="Bebas")
        pdf.set_char_spacing(0.25)
        pdf.text(MARGIN + 8.5, 15.1, "GORBUSHA")
        pdf.set_char_spacing(0)
        self._font("B", 14, INK)
        pdf.text(pdf.w - MARGIN - pdf.get_string_width(doc.title), 15, doc.title)
        self._font("", 8.5, DETAIL)
        line = f"№ {doc.number} от {doc.issued_at.strftime('%d.%m.%Y')}"
        pdf.text(pdf.w - MARGIN - pdf.get_string_width(line), 20.5, line)
        pdf.set_draw_color(*BORDER)
        pdf.set_line_width(0.3)
        pdf.line(MARGIN, 26, pdf.w - MARGIN, 26)
        pdf.set_line_width(0.2)

    def _parties(self, y: float) -> float:
        width = (self.pdf.w - 2 * MARGIN - 8) / 2
        left = self._party_layout(self.document.seller, width)
        right = self._party_layout(self.document.buyer, width)
        height = max(self._party_height(left), self._party_height(right))
        self._party_box(MARGIN, y, height, left)
        self._party_box(self.pdf.w - MARGIN - width, y, height, right)
        self.pdf.set_draw_color(*BORDER)
        self.pdf.line(self.pdf.w / 2, y + 1, self.pdf.w / 2, y + height - 1)
        return y + height

    def _party_layout(self, party: InvoiceParty, width: float) -> tuple[str, list[str], list[str]]:
        self._font("B", 10, INK)
        name = wrap(self.pdf, party.name or "—", width - 2)
        self._font("", 8, DETAIL)
        details: list[str] = []
        for value in party.details:
            details.extend(wrap(self.pdf, value, width - 2))
        return party.label, name, details

    @staticmethod
    def _party_height(layout: tuple[str, list[str], list[str]]) -> float:
        _label, name, details = layout
        height = 9 + len(name) * 4.4
        if details:
            height += 1.5 + len(details) * 3.6
        return height + 3

    def _party_box(
        self, x: float, y: float, height: float, layout: tuple[str, list[str], list[str]]
    ) -> None:
        pdf = self.pdf
        label, name, details = layout
        self._font("", 6.5, MUTED)
        pdf.text(x, y + 3.5, label.upper())
        cursor = y + 8
        self._font("B", 10, INK)
        cursor = draw_lines(pdf, x, cursor, name, 4.4)
        if details:
            cursor += 1.5
            self._font("", 8, DETAIL)
            draw_lines(pdf, x, cursor, details, 3.6)

    def _meta(self, y: float) -> float:
        entries = self.document.meta
        if not entries:
            return y
        pdf = self.pdf
        width = pdf.w - 2 * MARGIN
        column = width / len(entries)
        for index, (label, value) in enumerate(entries):
            x = MARGIN + column * index
            self._font("", 6.5, MUTED)
            pdf.text(x, y + 3.5, label.upper())
            self._font("", 8.5, INK)
            pdf.text(x, y + 8.5, fit(pdf, value, column - 4))
        return y + 10

    def _table(self, y: float) -> float:
        pdf = self.pdf
        y = self._table_head(y)
        for index, line in enumerate(self.document.lines):
            self._font("B", 8, INK)
            name_lines = wrap(pdf, line.name, COLUMNS[2][1] - 4)
            self._font("", 8, DETAIL)
            sku_lines = wrap(pdf, line.sku or "—", COLUMNS[1][1] - 4)
            height = max(7.5, max(len(name_lines), len(sku_lines)) * 3.8 + 3.4)
            if y + height > pdf.h - BOTTOM:
                y = self._page()
                y = self._table_head(y)
            pdf.set_draw_color(*BORDER)
            pdf.line(MARGIN, y + height, MARGIN + TABLE_WIDTH, y + height)
            values = (
                str(index + 1),
                line.sku or "—",
                line.name,
                str(line.quantity),
                money(line.price),
                money(line.total),
            )
            x = MARGIN
            for column, value in zip(COLUMNS, values, strict=True):
                _label, width, align = column
                total_column = column[0] == "Сумма"
                self._font("B" if total_column else "", 8, INK if total_column else DETAIL)
                if align == "left":
                    lines = name_lines if column[0] == "Наименование" else sku_lines
                    draw_lines(pdf, x + 2, y + 3.7, lines, 3.8)
                else:
                    text = fit(pdf, value, width - 3)
                    baseline = y + height / 2 + 1.15
                    if align == "right":
                        pdf.text(x + width - 2 - pdf.get_string_width(text), baseline, text)
                    else:
                        pdf.text(x + (width - pdf.get_string_width(text)) / 2, baseline, text)
                x += width
            y += height
        return y

    def _table_head(self, y: float) -> float:
        pdf = self.pdf
        self._font("B", 7.5, INK)
        x = MARGIN
        for label, width, align in COLUMNS:
            if align == "right":
                pdf.text(x + width - 2 - pdf.get_string_width(label), y + 5.2, label)
            elif align == "center":
                pdf.text(x + (width - pdf.get_string_width(label)) / 2, y + 5.2, label)
            else:
                pdf.text(x + 2, y + 5.2, label)
            x += width
        pdf.set_draw_color(*INK)
        pdf.set_line_width(0.3)
        pdf.line(MARGIN, y + 7.5, MARGIN + TABLE_WIDTH, y + 7.5)
        pdf.set_line_width(0.2)
        return y + 8

    def _total(self, y: float) -> float:
        pdf, doc = self.pdf, self.document
        if y + 9 > pdf.h - BOTTOM:
            y = self._page()
        pdf.set_draw_color(*INK)
        pdf.set_line_width(0.3)
        pdf.line(MARGIN, y, pdf.w - MARGIN, y)
        pdf.set_line_width(0.2)
        units = sum(line.quantity for line in doc.lines)
        self._font("", 8, MUTED)
        pdf.text(MARGIN, y + 5.5, f"Позиций: {len(doc.lines)} · Товаров: {units} шт.")
        self._font("B", 12, INK)
        total = f"Итого: {money(doc.total)}"
        pdf.text(pdf.w - MARGIN - pdf.get_string_width(total), y + 5.8, total)
        return y + 9

    def _note(self, y: float) -> float:
        if not self.document.note:
            return y
        pdf = self.pdf
        self._font("B", 8, INK)
        if y + 10 > pdf.h - BOTTOM:
            y = self._page()
        pdf.text(MARGIN, y + 3, "Комментарий")
        self._font("", 8, DETAIL)
        cursor = y + 7.5
        for line in wrap(pdf, self.document.note, TABLE_WIDTH):
            if cursor + 4 > pdf.h - BOTTOM:
                cursor = self._page() + 4
                self._font("", 8, DETAIL)
            pdf.text(MARGIN, cursor, line)
            cursor += 3.8
        return cursor - 3.8

    def _signatures(self, y: float) -> None:
        pdf = self.pdf
        if not self.document.signatures:
            return
        if y + 21 > pdf.h - BOTTOM:
            y = self._page()
        width = 80.0
        for index, (role, name) in enumerate(self.document.signatures[:2]):
            x = MARGIN if index == 0 else pdf.w - MARGIN - width
            self._font("", 6.5, MUTED)
            pdf.text(x, y + 3, role.upper())
            pdf.set_draw_color(*INK)
            pdf.set_line_width(0.25)
            pdf.line(x, y + 13, x + width, y + 13)
            pdf.set_line_width(0.2)
            self._font("", 8, DETAIL)
            pdf.text(x, y + 18, fit(pdf, name, width))
