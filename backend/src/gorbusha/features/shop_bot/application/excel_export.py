"""Building the Telegram catalogue workbook: one sheet per brand."""

import io
import re
from collections import defaultdict
from collections.abc import Sequence
from typing import Final

from openpyxl import Workbook
from openpyxl.styles import Border, Font, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.worksheet.worksheet import Worksheet

from gorbusha.core.documents.spreadsheets import append_row
from gorbusha.features.shop_bot.application.brands import brand_of
from gorbusha.features.shop_bot.application.catalog import ShopProduct
from gorbusha.features.shop_bot.domain.countries import country_label

HEADERS: Final = (
    "Выбрать (✓/✕)",
    "Количество",
    "Артикул",
    "Название",
    "Страна",
    "Бренд",
    "Модель",
    "Память",
    "Цвет",
    "Цена, ₽",
    "Остаток",
)
COLUMN_WIDTHS: Final = (15, 13, 18, 48, 22, 18, 24, 12, 16, 14, 12)
MAX_SHEET = 31
# «Все границы» в Excel: тонкая линия с каждой стороны каждой ячейки таблицы.
THIN: Final = Side(style="thin")
ALL_BORDERS: Final = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
# «Форматировать как таблицу» → «Белый, стиль таблицы: светлый 1».
TABLE_STYLE: Final = "TableStyleLight1"
INVALID_SHEET = re.compile(r"[\[\]:*?/\\]")


def build_export_workbook(products: Sequence[ShopProduct]) -> bytes:
    """All visible products grouped into one worksheet per brand."""
    grouped: dict[str, list[ShopProduct]] = defaultdict(list)
    for product in products:
        grouped[brand_of(product)].append(product)
    workbook = Workbook()
    workbook.remove(workbook.worksheets[0])
    if not grouped:
        sheet = workbook.create_sheet("Товары")
        _fill_sheet(sheet, "Товары", [])
        _format_as_table(sheet, "Products1")
    else:
        used: set[str] = set()
        for number, brand in enumerate(sorted(grouped, key=str.casefold), start=1):
            title = _sheet_title(brand, used)
            sheet = workbook.create_sheet(title)
            _fill_sheet(sheet, brand, grouped[brand])
            # Имя таблицы уникально в книге и латиницей: Excel не всегда принимает другие буквы.
            _format_as_table(sheet, f"Products{number}")
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _sheet_title(brand: str, used: set[str]) -> str:
    clean = INVALID_SHEET.sub(" ", brand).strip() or "Товары"
    base = clean[:MAX_SHEET]
    title = base
    index = 2
    while title.casefold() in used:
        suffix = f" ({index})"
        title = f"{base[: MAX_SHEET - len(suffix)]}{suffix}"
        index += 1
    used.add(title.casefold())
    return title


def _fill_sheet(sheet: Worksheet, brand: str, products: Sequence[ShopProduct]) -> None:
    sheet.append(list(HEADERS))
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for index, width in enumerate(COLUMN_WIDTHS, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = "A2"
    mark = DataValidation(type="list", formula1='"✓,✕,x,+"', allow_blank=True)
    quantity = DataValidation(
        type="whole", operator="between", formula1="1", formula2="9999", allow_blank=True
    )
    sheet.add_data_validation(mark)
    sheet.add_data_validation(quantity)
    for product in sorted(products, key=lambda item: (item.name.casefold(), item.sku.casefold())):
        append_row(
            sheet,
            [
                "",
                "",
                product.sku,
                product.name,
                _countries(product),
                brand,
                product.model,
                product.storage,
                product.color,
                float(product.price),
                product.stock,
            ],
        )
        row = sheet.max_row
        mark.add(f"A{row}")
        quantity.add(f"B{row}")


def _countries(product: ShopProduct) -> str:
    """Every country the product is offered from, each as a flag and its Russian name."""
    codes = product.countries or ((product.country,) if product.country.strip() else ())
    return ", ".join(country_label(code) for code in codes)


def _format_as_table(sheet: Worksheet, name: str) -> None:
    """Every cell framed on all sides and the range formatted as an Excel table."""
    # У таблицы Excel должна быть хотя бы одна строка данных: у пустого листа она пустая.
    last_row = max(sheet.max_row, 2)
    for row in sheet.iter_rows(min_row=1, max_row=last_row, max_col=len(HEADERS)):
        for cell in row:
            cell.border = ALL_BORDERS
    table = Table(displayName=name, ref=f"A1:{get_column_letter(len(HEADERS))}{last_row}")
    table.tableStyleInfo = TableStyleInfo(
        name=TABLE_STYLE,
        showFirstColumn=False,
        showLastColumn=False,
        showRowStripes=True,
        showColumnStripes=False,
    )
    sheet.add_table(table)
