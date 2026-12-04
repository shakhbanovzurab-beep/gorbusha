"""Building the catalogue export file: CSV, XLSX and Markdown (G1.6c)."""

import csv
import io
from collections.abc import Mapping, Sequence
from datetime import datetime
from decimal import Decimal

from openpyxl import Workbook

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
    "offers_count": "Предложений",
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
        "offers_count": row.offers_count,
        "updated_at": row.updated_at,
    }
    return values[field]


def _csv(fields: Sequence[str], rows: Sequence[CatalogRowFacts]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([FIELDS[field] for field in fields])
    for row in rows:
        writer.writerow([_text(value_of(field, row)) for field in fields])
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
    workbook = Workbook()
    sheet = workbook.create_sheet("Catalogue")
    sheet.append([FIELDS[field] for field in fields])
    for row in rows:
        sheet.append([_excel(value_of(field, row)) for field in fields])
    if offers:
        details = workbook.create_sheet("Предложения")
        details.append(
            [
                "Название",
                "Поставщик",
                "Страна",
                "Закупка",
                "Остаток",
                "Артикул",
                "Валюта",
                "Обновлено",
            ]
        )
        for row in rows:
            for offer in offers.get(row.key, ()):
                details.append(
                    [
                        row.name,
                        offer.vendor,
                        offer.country or "",
                        _excel(offer.price),
                        "" if offer.stock is None else offer.stock,
                        offer.sku or "",
                        offer.currency,
                        _excel(offer.uploaded_at),
                    ]
                )
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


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
