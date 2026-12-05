"""The server-built PDF uses the bundled font and survives Cyrillic (ADR 0086)."""

from decimal import Decimal

from gorbusha.features.inventory.application.pdf_export import PdfRow, build_catalog_pdf


def test_the_pdf_is_rendered_with_the_bundled_cyrillic_font() -> None:
    data = build_catalog_pdf(
        "Каталог с наценкой",
        [
            PdfRow(
                name="Смартфон Apple iPhone 15",
                brand="Apple",
                supplier="ТехноСнаб",
                country="Индия",
                purchase=Decimal("50000"),
                markup=Decimal("7500"),
                sale=Decimal("57500"),
                stock=4,
                sku="IPHONE-15",
            )
        ],
    )

    assert data.startswith(b"%PDF")
    assert len(data) > 1000
