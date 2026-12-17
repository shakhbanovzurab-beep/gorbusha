"""Branded invoice PDFs: layout, Cyrillic text, page breaks and inline responses."""

from datetime import UTC, datetime
from decimal import Decimal
from io import BytesIO

from pypdf import PdfReader

from gorbusha.core.pdf.invoice import InvoiceDocument, InvoiceLine, InvoiceParty
from gorbusha.core.pdf.invoice_pdf import build_invoice_pdf
from gorbusha.core.web.pdf import pdf_response

ISSUED = datetime(2026, 12, 17, 10, 30, tzinfo=UTC)


def document(lines: int = 2) -> InvoiceDocument:
    return InvoiceDocument(
        number="ЗК-00001",
        issued_at=ISSUED,
        seller=InvoiceParty(
            "Поставщик", "ООО Поставка", ("Контакт: Иван", "Телефон: +7 900 000-00-00")
        ),
        buyer=InvoiceParty("Магазин", "ТехноМир", ("Адрес: Москва, ТЦ Пример", "Telegram: @shop")),
        lines=tuple(
            InvoiceLine(
                sku=f"A-{index}",
                name=f"Смартфон модели {index} с длинным названием"
                if index == 1
                else f"Товар {index}",
                quantity=index,
                price=Decimal("1234.50"),
                total=Decimal("1234.50") * index,
            )
            for index in range(1, lines + 1)
        ),
        total=sum((Decimal("1234.50") * index for index in range(1, lines + 1)), Decimal("0")),
        meta=(("Статус", "Отправлен поставщику"), ("Оплата", "Оплачен")),
        note="Комментарий к заказу: доставка до павильона",
        signatures=(("Отпустил", "ООО Поставка"), ("Получил", "ТехноМир")),
    )


def text_of(data: bytes) -> tuple[int, str]:
    reader = PdfReader(BytesIO(data))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    return len(reader.pages), text


def test_the_invoice_is_branded_and_reads_cyrillic_data() -> None:
    data = build_invoice_pdf(document())

    pages, text = text_of(data)
    assert data.startswith(b"%PDF")
    assert pages == 1
    for part in (
        "GORBUSHA",
        "НАКЛАДНАЯ",
        "ЗК-00001",
        "ООО Поставка",
        "ТехноМир",
        "Смартфон модели 1",
        "1 234,50 ₽",
        "Итого",
        "ОТПУСТИЛ",
        "ПОЛУЧИЛ",
    ):
        assert part in text


def test_a_long_invoice_breaks_pages_with_repeated_branding() -> None:
    data = build_invoice_pdf(document(lines=120))

    pages, text = text_of(data)
    assert pages >= 2
    assert text.count("GORBUSHA") >= pages
    assert "стр. 2" in text


def test_pdf_response_opens_inline() -> None:
    response = pdf_response(b"%PDF", "Накладная ЗК-00001.pdf")

    assert response.media_type == "application/pdf"
    disposition = response.headers["content-disposition"]
    assert disposition.startswith("inline;")
    assert "filename*=UTF-8''" in disposition
    assert response.headers["cache-control"] == "private, no-store"
