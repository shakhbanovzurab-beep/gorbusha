"""Exporting the Telegram catalogue to Excel and importing a filled workbook."""

import io
from dataclasses import replace
from decimal import Decimal
from typing import cast

from openpyxl import Workbook, load_workbook
from openpyxl.workbook.workbook import Workbook as WorkbookType
from openpyxl.worksheet.worksheet import Worksheet

from gorbusha.features.inventory.contracts.assortment import StorefrontProduct
from gorbusha.features.shop_bot.application.brands import brand_of
from gorbusha.features.shop_bot.application.catalog import ShopProduct
from gorbusha.features.shop_bot.application.excel_export import HEADERS, build_export_workbook
from gorbusha.features.shop_bot.application.excel_import import parse_workbook
from gorbusha.features.shop_bot.contracts.bot import BotDocument, BotUser
from tests.features.shop_bot.support import (
    Step,
    labels,
    onboard,
    showcase,
    submit,
)
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

EXCEL_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
PHONE = StorefrontProduct(
    "p1", "A-1", "iPhone 15 128Gb Black", "Смартфоны", Decimal("1000"), 5, Decimal("700")
)
CASE = StorefrontProduct(
    "p2", "A-2", "Samsung Galaxy S26 Case", "Аксессуары", Decimal("500"), 3, Decimal("200")
)
CABLE = StorefrontProduct(
    "p3", "A-3", "Кабель USB-C", "Аксессуары", Decimal("250"), 4, Decimal("100")
)


def _product(ref: str, name: str, sku: str, brand: str, price: str) -> ShopProduct:
    return ShopProduct(
        ref,
        name,
        sku,
        brand,
        "Смартфоны",
        Decimal(price),
        5,
        "RUB",
        model=name,
        storage="128 Гб",
        color="Black",
    )


def _find_row(book: WorkbookType, sku: str) -> tuple[Worksheet, int]:
    for sheet in book.worksheets:
        for row in range(2, sheet.max_row + 1):
            if sheet.cell(row, 3).value == sku:
                return sheet, row
    raise AssertionError(f"SKU {sku} not found in workbook")


def _save(book: WorkbookType) -> bytes:
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def test_export_splits_products_by_brand_and_import_reads_selected_rows() -> None:
    products = (
        _product("p1", "iPhone 15 128Gb Black", "A-1", "Apple", "1000"),
        _product("p2", "iPhone 14 Pro 256Gb", "A-2", "", "900"),
        _product("p3", "Galaxy S26", "A-3", "Samsung", "800"),
        _product("p4", "Смартфон Samsung Galaxy A56", "A-4", "", "700"),
        _product("p5", "Кабель USB-C", "A-5", "", "250"),
    )
    assert brand_of(products[1]) == "Apple"
    assert brand_of(products[3]) == "Samsung"
    assert brand_of(products[4]) == "Другое"

    content = build_export_workbook(products)
    book = load_workbook(io.BytesIO(content))
    assert set(book.sheetnames) == {"Apple", "Samsung", "Другое"}
    for sheet in book.worksheets:
        assert tuple(cell.value for cell in sheet[1]) == HEADERS
    apple = _skus_by_sheet(book, "Apple")
    assert apple == {"A-1", "A-2"}
    assert _skus_by_sheet(book, "Samsung") == {"A-3", "A-4"}
    assert _skus_by_sheet(book, "Другое") == {"A-5"}

    _mark(book, "A-1", "✓", 2)
    _mark(book, "A-3", "x", 3)
    _mark(book, "A-5", "✕", 4)
    rows = parse_workbook(_save(book))
    assert [(row.sku, row.quantity) for row in rows] == [
        ("A-1", 2),
        ("A-3", 3),
        ("A-5", 4),
    ]
    assert {row.sheet for row in rows} == {"Apple", "Samsung", "Другое"}


def test_export_gives_every_known_brand_its_sheet_and_shows_countries_with_flags() -> None:
    products = (
        _product("p1", "Пылесос Dyson V15 Detect", "B-1", "", "50000"),
        _product("p2", "JBL Flip 6 Black", "B-2", "", "9000"),
        _product("p3", "Sony WH-1000XM5", "B-3", "", "30000"),
        replace(
            _product("p4", "iPhone 17 Pro 256Gb", "B-4", "Apple", "120000"),
            countries=("AE", "HK"),
        ),
        replace(_product("p5", "Galaxy S26", "B-5", "Samsung", "80000"), country="ОАЭ"),
    )

    book = load_workbook(io.BytesIO(build_export_workbook(products)))
    country = HEADERS.index("Страна") + 1

    assert HEADERS.index("Страна") == HEADERS.index("Название") + 1
    assert set(book.sheetnames) == {"Apple", "Dyson", "JBL", "Samsung", "Sony"}
    apple, row = _find_row(book, "B-4")
    assert apple.cell(row, country).value == "🇦🇪 ОАЭ, 🇭🇰 Гонконг"
    samsung, row = _find_row(book, "B-5")
    assert samsung.cell(row, country).value == "🇦🇪 ОАЭ"
    dyson, row = _find_row(book, "B-1")
    assert dyson.cell(row, country).value in (None, "")


def _skus_by_sheet(book: WorkbookType, name: str) -> set[str]:
    sheet = book[name]
    return {str(sheet.cell(row, 3).value) for row in range(2, sheet.max_row + 1)}


def _mark(book: WorkbookType, sku: str, mark: str, quantity: int | str) -> None:
    sheet, row = _find_row(book, sku)
    sheet.cell(row, 1).value = mark
    sheet.cell(row, 2).value = quantity


async def test_download_sends_the_brand_workbook_and_upload_asks_for_it(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    sc = await showcase(db, products=(PHONE, CASE, CABLE), categories=("Смартфоны",))
    buyer = BotUser(621, "buyer", "Иван")
    next_id = await onboard(sc, buyer, 1)
    await submit(sc, Step(621, buyer, next_id, callback="download", message_id=1))
    target, filename, content, caption = sc.sender.documents[-1]
    assert target.chat_id == 621
    assert filename == "gorbusha-catalog.xlsx"
    assert "по брендам" in caption
    book = load_workbook(io.BytesIO(content))
    assert set(book.sheetnames) == {"Apple", "Samsung", "Другое"}
    assert _skus_by_sheet(book, "Apple") == {"A-1"}
    assert _skus_by_sheet(book, "Samsung") == {"A-2"}
    assert _skus_by_sheet(book, "Другое") == {"A-3"}

    await submit(sc, Step(621, buyer, next_id + 1, callback="upload", message_id=1))
    assert "отправьте файл" in sc.sender.edited[-1][1].lower()
    assert "Скачать прайс" in labels(sc.sender.keyboards[-1])


async def test_import_adds_valid_items_and_reports_all_invalid_rows(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    sc = await showcase(db, products=(PHONE, CASE, CABLE), categories=("Смартфоны",))
    buyer = BotUser(622, "buyer2", "Пётр")
    next_id = await onboard(sc, buyer, 1)
    await submit(sc, Step(622, buyer, next_id, callback="download", message_id=1))
    content = sc.sender.documents[-1][2]
    book = load_workbook(io.BytesIO(content))
    _mark(book, "A-1", "✓", 2)
    sheet, row = _find_row(book, "A-1")
    sheet.cell(row, HEADERS.index("Цена, ₽") + 1).value = 900
    _mark(book, "A-2", "x", 4)
    _mark(book, "A-3", "✓", "abc")
    other = book["Другое"]
    other.append(["", "", "NOPE", "Исчезнувший товар", "", "Другое", "", "", "", 100, 1])
    marked_row = other.max_row
    other.cell(marked_row, 1).value = "✓"
    other.cell(marked_row, 2).value = 1
    data = _save(book)
    sc.sender.downloads["file-1"] = data

    await submit(
        sc,
        Step(
            622,
            buyer,
            next_id + 1,
            document=BotDocument("file-1", "order.xlsx", EXCEL_MIME, len(data)),
        ),
    )
    report = "\n".join(text for _, text in sc.sender.sent if "Импорт заказа из Excel" in text)
    assert "Добавлено в корзину: 1 поз. · 2 шт." in report
    assert "iPhone 15 128Gb Black" in report
    assert "изменилась с 900 ₽ на 1 000 ₽" in report
    assert "Samsung Galaxy S26 Case" in report
    assert "доступно 3 шт." in report
    assert "Укажите целое количество от 1 до 9999." in report
    assert "Исчезнувший товар" in report
    assert "не найден в актуальном каталоге" in report
    assert labels(sc.sender.keyboards[-1]) == ["Корзина", "В меню"]

    customer = await sc.customers.touch(sc.account, buyer)
    lines = await sc.carts.lines(sc.account, customer.id)
    assert [(line.ref, line.quantity, line.price) for line in lines] == [("p1", 2, Decimal("1000"))]


async def test_import_accounts_for_items_already_in_the_cart(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    sc = await showcase(db, products=(PHONE,), categories=("Смартфоны",))
    buyer = BotUser(623, "buyer3", "Анна")
    next_id = await onboard(sc, buyer, 1)
    await submit(sc, Step(623, buyer, next_id, callback="add:p1", message_id=1))
    await submit(sc, Step(623, buyer, next_id + 1, callback="download", message_id=1))
    content = sc.sender.documents[-1][2]

    too_many = load_workbook(io.BytesIO(content))
    _mark(too_many, "A-1", "✓", 5)
    sc.sender.downloads["file-2"] = _save(too_many)
    await submit(
        sc,
        Step(
            623,
            buyer,
            next_id + 2,
            document=BotDocument("file-2", "too-many.xlsx", EXCEL_MIME),
        ),
    )
    report = "\n".join(text for _, text in sc.sender.sent if "Импорт заказа из Excel" in text)
    assert "доступно 4 шт. (в корзине уже 1 шт.)" in report
    customer = await sc.customers.touch(sc.account, buyer)
    assert [line.quantity for line in await sc.carts.lines(sc.account, customer.id)] == [1]

    valid = load_workbook(io.BytesIO(content))
    _mark(valid, "A-1", "✓", 4)
    sc.sender.downloads["file-3"] = _save(valid)
    await submit(
        sc,
        Step(
            623,
            buyer,
            next_id + 3,
            document=BotDocument("file-3", "valid.xlsx", EXCEL_MIME),
        ),
    )
    report = "\n".join(text for _, text in sc.sender.sent if "Импорт заказа из Excel" in text)
    assert "Добавлено в корзину: 1 поз. · 4 шт." in report
    assert [line.quantity for line in await sc.carts.lines(sc.account, customer.id)] == [5]


async def test_import_refuses_wrong_files_missing_downloads_and_empty_selection(
    db: DatabaseAccess, run_slot: RunSlot
) -> None:
    del run_slot
    sc = await showcase(db, products=(PHONE,), categories=("Смартфоны",))
    buyer = BotUser(624, "buyer4", "Ольга")
    next_id = await onboard(sc, buyer, 1)

    await submit(
        sc,
        Step(624, buyer, next_id, document=BotDocument("file-1", "order.txt", "text/plain")),
    )
    assert "Отправьте файл Excel" in sc.sender.sent[-1][1]

    await submit(
        sc,
        Step(
            624,
            buyer,
            next_id + 1,
            document=BotDocument("missing", "order.xlsx", EXCEL_MIME),
        ),
    )
    assert "Не удалось скачать файл из Telegram" in sc.sender.sent[-1][1]

    sc.sender.downloads["bad"] = b"not a workbook"
    await submit(
        sc,
        Step(624, buyer, next_id + 2, document=BotDocument("bad", "order.xlsx", EXCEL_MIME)),
    )
    assert "Не удалось прочитать файл" in sc.sender.sent[-1][1]

    await submit(
        sc,
        Step(
            624,
            buyer,
            next_id + 3,
            document=BotDocument("big", "order.xlsx", EXCEL_MIME, 11 * 1024 * 1024),
        ),
    )
    assert "Файл больше 10 МБ" in sc.sender.sent[-1][1]

    content = build_export_workbook((_product("p1", "Phone", "A-1", "Apple", "1000"),))
    sc.sender.downloads["empty"] = content
    await submit(
        sc,
        Step(624, buyer, next_id + 4, document=BotDocument("empty", "empty.xlsx", EXCEL_MIME)),
    )
    assert "не отмечено ни одного товара" in sc.sender.sent[-1][1]

    no_marks = Workbook()
    cast("Worksheet", no_marks.active).append(["foo", "bar"])
    sc.sender.downloads["no-header"] = _save(no_marks)
    await submit(
        sc,
        Step(
            624,
            buyer,
            next_id + 5,
            document=BotDocument("no-header", "foreign.xlsx", EXCEL_MIME),
        ),
    )
    assert "Не найдены листы с колонками" in sc.sender.sent[-1][1]
