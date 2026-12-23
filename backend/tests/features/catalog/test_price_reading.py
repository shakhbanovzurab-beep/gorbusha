"""Reading price lists of every shape and format into offers (`PRICE_LIST_READER`)."""

import io
from decimal import Decimal

from docx import Document
from openpyxl import Workbook

from gorbusha.features.catalog.application.price_reading import display_name
from gorbusha.features.catalog.contracts.price_lists import ReadPriceList
from gorbusha.features.catalog.domain.price_intake.enums import PriceType
from gorbusha.features.catalog.domain.price_intake.models import CanonicalRow
from tests.features.catalog.intake_bench import code_reader

type Rows = list[list[object]]


def _book(*sheets: tuple[str, Rows]) -> bytes:
    workbook = Workbook()
    for sheet in workbook.worksheets:
        workbook.remove(sheet)
    for name, rows in sheets:
        sheet = workbook.create_sheet(name)
        for row in rows:
            sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


async def _read(filename: str, data: bytes) -> ReadPriceList:
    return await code_reader().read(filename, data)


async def test_header_variants_name_price_and_stock() -> None:
    data = _book(
        (
            "Лист1",
            [
                ["Наименование товара", "Цена, ₽", "Кол-во, шт"],
                ["Galaxy S25 256GB", "89 990 ₽", "3"],
            ],
        )
    )
    read = await _read("price.xlsx", data)
    offer = read.offers[0]
    assert (offer.name, offer.brand, offer.stock) == ("Samsung Galaxy S25 256GB", "Samsung", 3)
    assert offer.prices == {"base": Decimal("89990.00")}


async def test_purchase_and_retail_are_both_kept() -> None:
    read = await _read(
        "p.xlsx", _book(("Прайс", [["Товар", "Закупка", "Розница"], ["Dyson V15", 45000, 59990]]))
    )
    offer = read.offers[0]
    assert offer.brand == "Dyson"
    assert offer.prices == {"purchase": Decimal("45000.00"), "retail": Decimal("59990.00")}


async def test_every_sheet_is_read_whatever_its_price_header() -> None:
    data = _book(
        ("Apple", [["Модель", "Цена опт"], ["iPhone 16 128GB", 65000]]),
        ("Samsung", [["Модель", "Цена"], ["Galaxy S25 256GB", 80000]]),
    )
    read = await _read("p.xlsx", data)
    assert [(offer.brand, dict(offer.prices)) for offer in read.offers] == [
        ("Apple", {"wholesale": Decimal("65000.00")}),
        ("Samsung", {"base": Decimal("80000.00")}),
    ]


async def test_dollars_become_roubles_and_an_unknown_rate_is_reported() -> None:
    data = _book(
        (
            "Price",
            [
                ["Product", "Price", "Currency"],
                ["MacBook Air 13 M4", "1,299.00", "USD"],
                ["Mi Band 9", "199", "CNY"],
            ],
        )
    )
    read = await _read("p.xlsx", data)
    assert [(offer.name, offer.prices["base"], offer.source_currency) for offer in read.offers] == [
        ("Apple MacBook Air 13 M4", Decimal("116910.00"), "USD")
    ]
    assert [problem.code for problem in read.problems] == ["currency_without_rate"]


async def test_sections_become_categories_and_stock_rows_are_kept() -> None:
    data = _book(
        (
            "Лист1",
            [
                ["Наименование", "Цена", "Остаток"],
                ["Смартфоны"],
                ["iPhone 16 128GB", "69 990", 2],
                ["Наушники"],
                ["AirPods 4", "", 5],
            ],
        )
    )
    read = await _read("p.xlsx", data)
    assert [
        (offer.name, offer.category, offer.stock, dict(offer.prices)) for offer in read.offers
    ] == [
        ("Apple iPhone 16 128GB", "Смартфоны", 2, {"base": Decimal("69990.00")}),
        ("Apple AirPods 4", "Наушники", 5, {}),
    ]
    assert not read.problems


async def test_a_category_sheet_names_the_category_not_the_brand() -> None:
    read = await _read(
        "p.xlsx", _book(("Смартфоны", [["Наименование", "Цена"], ["Redmi Note 14 8/256", 21990]]))
    )
    assert (read.offers[0].brand, read.offers[0].category) == ("Xiaomi", "Смартфоны")


async def test_a_warehouse_named_like_money_is_not_a_price() -> None:
    data = _book(("Лист1", [["Наименование", "Рубин", "Цена"], ["iPhone 16 128GB", 4, 69990]]))
    read = await _read("p.xlsx", data)
    assert read.offers[0].prices == {"base": Decimal("69990.00")}


async def test_csv_in_cp1251_with_semicolons() -> None:
    text = "Наименование;Артикул;Цена\niPhone 16 128GB;MYE73;69 990\nКабель USB-C;C1;590\n"
    read = await _read("price.csv", text.encode("cp1251"))
    assert [(offer.name, offer.sku, offer.prices["base"]) for offer in read.offers] == [
        ("Apple iPhone 16 128GB", "MYE73", Decimal("69990.00")),
        ("Кабель USB-C", "C1", Decimal("590.00")),
    ]


async def test_tab_separated_text_and_an_html_table() -> None:
    tsv = "Наименование\tЦена\nAirPods 4\t12990\n".encode()
    assert (await _read("price.txt", tsv)).offers[0].prices["base"] == Decimal("12990.00")
    html = (
        "<html><body><table><tr><th>Наименование</th><th>Цена</th></tr>"
        "<tr><td>iPad Air 11 M3</td><td>64&nbsp;990</td></tr></table></body></html>"
    )
    read = await _read("price.html", html.encode())
    assert (read.offers[0].name, read.offers[0].prices["base"]) == (
        "Apple iPad Air 11 M3",
        Decimal("64990.00"),
    )


async def test_a_word_document_is_read_by_its_lines() -> None:
    document = Document()
    document.add_paragraph("iPhone 16 128GB Black 🇮🇳 69 990")
    buffer = io.BytesIO()
    document.save(buffer)
    read = await _read("price.docx", buffer.getvalue())
    assert [(offer.region, offer.prices["base"]) for offer in read.offers] == [
        ("IN", Decimal("69990.00"))
    ]


async def test_dated_brand_blocks_are_read_without_a_model() -> None:
    data = _book(("Apple", [["16 Pro 256 Desert"], ["18 Nov 🇮🇳 104 500"], ["18 Nov 🇺🇸 101 000"]]))
    read = await _read("p.xlsx", data)
    assert sorted((offer.region, offer.prices["base"]) for offer in read.offers) == [
        ("IN", Decimal("104500.00")),
        ("US", Decimal("101000.00")),
    ]


async def test_missing_brand_is_taken_from_the_sheet_name() -> None:
    data = _book(
        (
            "Samsung",
            [
                ["A075 F/DS 4+ 64Gb Black"],
                ["52087724662", "21 Dec", "🇦🇪 AE", "10 000", 68],
            ],
        )
    )
    read = await _read("Price - List 19.12.26.xlsx", data)

    assert (read.offers[0].name, read.offers[0].brand) == (
        "Samsung A075 F/DS 4+ 64Gb Black",
        "Samsung",
    )


async def test_a_model_supplied_brand_is_added_to_the_name_when_absent() -> None:
    row = CanonicalRow(
        brand="Samsung",
        model="A075 F/DS",
        raw_name="A075 F/DS 4+ 64Gb Black",
        price=Decimal("10000"),
        price_type=PriceType.BASE,
        raw_payload={"line": "A075 F/DS 4+ 64Gb Black 10 000", "extraction": "llm"},
    )

    assert display_name(row) == "Samsung A075 F/DS 4+ 64Gb Black"
    assert display_name(row.model_copy(update={"raw_name": "Samsung A075 F/DS 4+ 64Gb Black"})) == (
        "Samsung A075 F/DS 4+ 64Gb Black"
    )


async def test_files_with_nothing_to_read_are_refused_with_a_code() -> None:
    assert (await _read("p.xlsx", b"")).fatal == "empty_file"
    assert (await _read("p.bin", b"\x00\x01\x02garbage")).fatal == "unsupported_file"
    assert (await _read("scan.pdf", b"%PDF-1.4 broken")).fatal in {"unreadable_file", "no_text"}
