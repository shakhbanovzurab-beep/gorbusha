"""Building the Telegram catalogue workbook: one sheet per brand."""

import io
import re
from collections import defaultdict
from collections.abc import Sequence
from typing import Final

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet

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
    else:
        used: set[str] = set()
        for brand in sorted(grouped, key=str.casefold):
            title = _sheet_title(brand, used)
            sheet = workbook.create_sheet(title)
            _fill_sheet(sheet, brand, grouped[brand])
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
        sheet.append(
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
            ]
        )
        row = sheet.max_row
        mark.add(f"A{row}")
        quantity.add(f"B{row}")


def _countries(product: ShopProduct) -> str:
    """Every country the product is offered from, each as a flag and its Russian name."""
    codes = product.countries or ((product.country,) if product.country.strip() else ())
    return ", ".join(country_label(code) for code in codes)
