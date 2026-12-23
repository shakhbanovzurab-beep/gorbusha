"""Building the catalogue export file: CSV, XLSX and Markdown (G1.6c)."""

import csv
import io
from collections.abc import Mapping, Sequence
from datetime import datetime
from decimal import Decimal
from typing import Any

from gorbusha.core.documents.spreadsheets import append_row, csv_text
from gorbusha.features.catalog.application.catalog_reads import CatalogRowFacts, OfferFacts

FIELDS: Mapping[str, str] = {
    "name": "Название",
    "brand": "Бренд",
    "category": "Категория",
    "purchase": "Закупка",
    "sale": "Цена продажи",
    "margin": "Маржа",
    "stock": "Остаток",
    "supplier": "Поставщик",
    "country": "Страна",
    "sku": "Артикул",
    "offers_count": "Всего предложений",
    "updated_at": "Обновлено",
}
TYPES: Mapping[str, str] = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "md": "text/markdown; charset=utf-8",
}
EXTENSIONS: Mapping[str, str] = {"csv": "csv", "xlsx": "xlsx", "md": "md"}


def build_export(
    export_format: str,
    fields: Sequence[str],
    rows: Sequence[CatalogRowFacts],
    offers: Mapping[str, Sequence[OfferFacts]] | None = None,
) -> tuple[bytes, str, str]:
    """The file's bytes, its content type and extension; an unknown format is refused first."""
    if export_format == "csv":
        return _csv(fields, rows), TYPES["csv"], EXTENSIONS["csv"]
    if export_format == "xlsx":
        return _xlsx(fields, rows, offers or {}), TYPES["xlsx"], EXTENSIONS["xlsx"]
    if export_format == "md":
        return _markdown(fields, rows), TYPES["md"], EXTENSIONS["md"]
    raise ValueError(f"unsupported export format {export_format}")


def value_of(field: str, row: CatalogRowFacts) -> object:
    values: dict[str, object] = {
        "name": row.name,
        "brand": row.brand,
        "category": row.category,
        "purchase": row.purchase,
        "sale": row.sale,
        "margin": row.margin,
        "stock": "" if row.stock is None else row.stock,
        "supplier": row.best_offer.vendor,
        "country": row.best_offer.country or "",
        "sku": row.best_offer.sku or "",
        "offers_count": row.offers_count,
        "updated_at": row.updated_at,
    }
    return values[field]


def _csv(fields: Sequence[str], rows: Sequence[CatalogRowFacts]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([FIELDS[field] for field in fields])
    for row in rows:
        writer.writerow([csv_text(_text(value_of(field, row))) for field in fields])
    return buffer.getvalue().encode("utf-8-sig")


def _markdown(fields: Sequence[str], rows: Sequence[CatalogRowFacts]) -> bytes:
    lines = ["| " + " | ".join(FIELDS[field] for field in fields) + " |"]
    lines.append("| " + " | ".join("---" for _ in fields) + " |")
    for row in rows:
        cells = [_text(value_of(field, row)).replace("|", "\\|") for field in fields]
        lines.append("| " + " | ".join(cells) + " |")
    return ("\n".join(lines) + "\n").encode("utf-8")


def _xlsx(
    fields: Sequence[str],
    rows: Sequence[CatalogRowFacts],
    offers: Mapping[str, Sequence[OfferFacts]],
) -> bytes:
    """One row per supplier offer: a product with 11 offers takes 11 lines."""
    from openpyxl import Workbook  # noqa: PLC0415 — библиотека грузится с первой выгрузкой

    workbook = Workbook()
    sheet = workbook.create_sheet("Catalogue")
    sheet.append([FIELDS[field] for field in fields])
    for row in rows:
        found = offers.get(row.key)
        if not found:
            append_row(sheet, [_excel(value_of(field, row)) for field in fields])
            continue
        for offer in found:
            append_row(sheet, [_offer_cell(field, row, offer) for field in fields])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _offer_cell(field: str, row: CatalogRowFacts, offer: OfferFacts) -> object:
    """A cell of one offer's line; the product's own columns repeat on every line."""
    values: dict[str, Any] = {
        "purchase": offer.price,
        "sale": row.sale if offer.sale is None else offer.sale,
        "margin": row.margin if offer.margin is None else offer.margin,
        "stock": "" if offer.stock is None else offer.stock,
        "supplier": offer.vendor,
        "country": offer.country or "",
        "sku": offer.sku or "",
        "updated_at": offer.uploaded_at,
    }
    return _excel(values.get(field, value_of(field, row)))


def _excel(value: object) -> object:
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def _text(value: object) -> str:
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)
