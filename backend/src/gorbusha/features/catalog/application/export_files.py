"""Building the catalogue export file: CSV, XLSX and Markdown (G1.6c)."""

import csv
import io
from collections.abc import Mapping, Sequence
from datetime import datetime
from decimal import Decimal

from gorbusha.core.documents.spreadsheets import append_row, csv_text
from gorbusha.features.catalog.application.export_lines import ExportLine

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
    export_format: str, fields: Sequence[str], lines: Sequence[ExportLine]
) -> tuple[bytes, str, str]:
    """The file's bytes, its content type and extension; an unknown format is refused first."""
    if export_format == "csv":
        return _csv(fields, lines), TYPES["csv"], EXTENSIONS["csv"]
    if export_format == "xlsx":
        return _xlsx(fields, lines), TYPES["xlsx"], EXTENSIONS["xlsx"]
    if export_format == "md":
        return _markdown(fields, lines), TYPES["md"], EXTENSIONS["md"]
    raise ValueError(f"unsupported export format {export_format}")


def value_of(field: str, line: ExportLine) -> object:
    """A cell of one position; the product's own columns repeat on every line of it."""
    row, offer = line.row, line.offer
    values: dict[str, object] = {
        "name": row.name,
        "brand": row.brand,
        "category": row.category,
        "purchase": offer.price,
        "sale": row.sale if offer.sale is None else offer.sale,
        "margin": row.margin if offer.margin is None else offer.margin,
        "stock": "" if offer.stock is None else offer.stock,
        "supplier": offer.vendor,
        "country": offer.country or "",
        "sku": offer.sku or "",
        "offers_count": row.offers_count,
        "updated_at": offer.uploaded_at,
    }
    return values[field]


def _csv(fields: Sequence[str], lines: Sequence[ExportLine]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([FIELDS[field] for field in fields])
    for line in lines:
        writer.writerow([csv_text(_text(value_of(field, line))) for field in fields])
    return buffer.getvalue().encode("utf-8-sig")


def _markdown(fields: Sequence[str], lines: Sequence[ExportLine]) -> bytes:
    written = ["| " + " | ".join(FIELDS[field] for field in fields) + " |"]
    written.append("| " + " | ".join("---" for _ in fields) + " |")
    for line in lines:
        cells = [_text(value_of(field, line)).replace("|", "\\|") for field in fields]
        written.append("| " + " | ".join(cells) + " |")
    return ("\n".join(written) + "\n").encode("utf-8")


def _xlsx(fields: Sequence[str], lines: Sequence[ExportLine]) -> bytes:
    """A workbook of one sheet, a row per position."""
    from openpyxl import Workbook  # noqa: PLC0415 — библиотека грузится с первой выгрузкой

    workbook = Workbook()
    sheet = workbook.create_sheet("Catalogue")
    sheet.append([FIELDS[field] for field in fields])
    for line in lines:
        append_row(sheet, [_excel(value_of(field, line)) for field in fields])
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
