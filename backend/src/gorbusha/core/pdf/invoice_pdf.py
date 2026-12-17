"""Server-rendered branded invoice PDFs shared by the orders and sales slices."""

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from importlib.resources import as_file, files  # nosemgrep

from fpdf import FPDF

from gorbusha.core.pdf.invoice import (
    ACCENT,
    BORDER,
    BOTTOM,
    CARD,
    COLUMNS,
    CONTENT_Y,
    DETAIL,
    HEADER,
    INK,
    MARGIN,
    MUTED,
    STRIPE,
    TABLE_WIDTH,
    WHITE,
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
def _assets() -> Iterator[tuple[str, str, str]]:
    with ExitStack() as stack:
        regular = stack.enter_context(as_file(files("gorbusha.assets").joinpath("DejaVuSans.ttf")))
        bold = stack.enter_context(
            as_file(files("gorbusha.assets").joinpath("DejaVuSans-Bold.ttf"))
        )
        logo = stack.enter_context(as_file(files("gorbusha.assets").joinpath("gorbusha-mark.png")))
        yield str(regular), str(bold), str(logo)


def build_invoice_pdf(document: InvoiceDocument) -> bytes:
    """Render one A4 portrait invoice with the bundled brand mark and DejaVu fonts."""
    with _assets() as (regular, bold, logo):
        pdf = _InvoicePdf(document.number)
        pdf.add_font("DejaVu", "", regular)
        pdf.add_font("DejaVu", "B", bold)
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

    def _font(self, style: str, size: float, color: Color) -> None:
        self.pdf.set_font("DejaVu", style, size)
        self.pdf.set_text_color(*color)

    def _header(self) -> None:
        pdf, doc = self.pdf, self.document
        pdf.set_fill_color(*INK)
        pdf.rect(0, 0, pdf.w, HEADER, style="F")
        pdf.image(self.logo, x=MARGIN, y=8.5, w=15, h=15)
        self._font("B", 15, WHITE)
        pdf.text(33, 16, "GORBUSHA")
        self._font("", 7.5, (180, 180, 180))
        pdf.text(33, 21.5, "Торговая площадка электроники")
        self._font("B", 17, WHITE)
        pdf.text(pdf.w - MARGIN - pdf.get_string_width(doc.title), 16.5, doc.title)
        self._font("", 8.5, (228, 228, 228))
        line = f"№ {doc.number} от {doc.issued_at.strftime('%d.%m.%Y')}"
        pdf.text(pdf.w - MARGIN - pdf.get_string_width(line), 22, line)
        pdf.set_fill_color(*ACCENT)
        pdf.rect(0, HEADER, pdf.w, 1.1, style="F")

    def _parties(self, y: float) -> float:
        width = (self.pdf.w - 2 * MARGIN - 6) / 2
        left = self._party_layout(self.document.seller, width)
        right = self._party_layout(self.document.buyer, width)
        height = max(self._party_height(left), self._party_height(right))
        self._party_box(MARGIN, y, width, height, left)
        self._party_box(self.pdf.w - MARGIN - width, y, width, height, right)
        return y + height

    def _party_layout(self, party: InvoiceParty, width: float) -> tuple[str, list[str], list[str]]:
        self._font("B", 10.5, INK)
        name = wrap(self.pdf, party.name or "—", width - 9)
        self._font("", 8, DETAIL)
        details: list[str] = []
        for value in party.details:
            details.extend(wrap(self.pdf, value, width - 9))
        return party.label, name, details

    @staticmethod
    def _party_height(layout: tuple[str, list[str], list[str]]) -> float:
        _label, name, details = layout
        height = 11 + len(name) * 4.6
        if details:
            height += 2 + len(details) * 3.7
        return height + 4

    def _party_box(
        self,
        x: float,
        y: float,
        width: float,
        height: float,
        layout: tuple[str, list[str], list[str]],
    ) -> None:
        pdf = self.pdf
        label, name, details = layout
        pdf.set_fill_color(*CARD)
        pdf.rect(x, y, width, height, style="F", round_corners=True, corner_radius=2)
        pdf.set_fill_color(*INK)
        pdf.rect(x, y, 1.3, height, style="F")
        self._font("", 6.5, MUTED)
        pdf.text(x + 5, y + 5, label.upper())
        cursor = y + 9
        self._font("B", 10.5, INK)
        cursor = draw_lines(pdf, x + 5, cursor, name, 4.6)
        if details:
            cursor += 1.8
            self._font("", 8, DETAIL)
            draw_lines(pdf, x + 5, cursor, details, 3.7)

    def _meta(self, y: float) -> float:
        entries = self.document.meta
        if not entries:
            return y
        pdf = self.pdf
        width = pdf.w - 2 * MARGIN
        column = width / len(entries)
        pdf.set_fill_color(*CARD)
        pdf.rect(MARGIN, y, width, 13, style="F", round_corners=True, corner_radius=2)
        for index, (label, value) in enumerate(entries):
            x = MARGIN + 4 + column * index
            self._font("", 6.5, MUTED)
            pdf.text(x, y + 4.5, label.upper())
            self._font("B", 8.5, INK)
            pdf.text(x, y + 9.5, fit(pdf, value, column - 7))
        return y + 13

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
            if index % 2 == 0:
                pdf.set_fill_color(*STRIPE)
                pdf.rect(MARGIN, y, TABLE_WIDTH, height, style="F")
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
        pdf.set_fill_color(*INK)
        pdf.rect(MARGIN, y, TABLE_WIDTH, 8, style="F")
        self._font("B", 7.5, WHITE)
        x = MARGIN
        for label, width, align in COLUMNS:
            if align == "right":
                pdf.text(x + width - 2 - pdf.get_string_width(label), y + 5.2, label)
            elif align == "center":
                pdf.text(x + (width - pdf.get_string_width(label)) / 2, y + 5.2, label)
            else:
                pdf.text(x + 2, y + 5.2, label)
            x += width
        return y + 8

    def _total(self, y: float) -> float:
        pdf, doc = self.pdf, self.document
        if y + 9 > pdf.h - BOTTOM:
            y = self._page()
        pdf.set_draw_color(*INK)
        pdf.line(MARGIN, y, pdf.w - MARGIN, y)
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
            pdf.line(x, y + 13, x + width, y + 13)
            self._font("", 8, DETAIL)
            pdf.text(x, y + 18, fit(pdf, name, width))
