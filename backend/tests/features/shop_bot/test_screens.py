"""Pure screens, cards and classifiers of the showcase."""

from dataclasses import replace
from decimal import Decimal

from gorbusha.features.inventory.contracts.assortment import StorefrontProduct
from gorbusha.features.shop_bot.application.catalog import _storefront
from gorbusha.features.shop_bot.application.families import details_of, family_of
from gorbusha.features.shop_bot.application.menu_screens import main_menu
from gorbusha.features.shop_bot.application.screens import (
    ai_answer,
    catalog_page,
    contact,
    country_flag,
    product_card,
)
from gorbusha.features.shop_bot.application.settings import SettingsFacts
from gorbusha.features.shop_bot.contracts.bot import BotKeyboard
from gorbusha.features.shop_bot.domain.products import ShopProduct

PRODUCT = ShopProduct(
    "p4",
    "iPhone 18 Pro 512Gb Silver",
    "A-4",
    "Apple",
    "phones",
    Decimal("133450"),
    5,
    "RUB",
    model="iPhone 18 Pro",
    storage="512 Гб",
    color="Silver",
    country="JP",
    countries=("JP", "IN"),
)
SETTINGS = SettingsFacts(
    enabled=True,
    title="Витрина",
    description="Телефоны и аксессуары",
    manager_username="shop_manager",
    contact_phone="+7 999 000-00-00",
    payment_terms="Картой при получении",
    delivery_terms="СДЭК",
)
SHOP_PRODUCT = ShopProduct("p1", "Phone", "A-1", "", "phones", Decimal("1000"), 5, "RUB")


def _labels(keyboard: BotKeyboard) -> list[str]:
    return [button.text for row in keyboard for button in row]


def test_the_classifier_names_the_model_line_and_its_details() -> None:
    product = ShopProduct(
        "p2",
        "iPhone 16 Pro 256Gb Desert",
        "A-2",
        "Apple",
        "phones",
        Decimal("1000"),
        5,
        "RUB",
    )

    assert family_of(product) == "iPhone 16 Pro"
    details = details_of(product)
    assert (details.model, details.storage, details.color) == (
        "iPhone 16 Pro",
        "256 Гб",
        "Desert",
    )
    unnamed = replace(product, name="Apple iPhone 17 Pro 512Gb Blue", brand="")
    assert family_of(unnamed) == "iPhone 17 Pro"


def test_a_category_page_offers_price_sorting() -> None:
    _, keyboard = catalog_page("iPhone 18 Pro", (SHOP_PRODUCT,), has_next=False, show_sort=True)

    assert _labels(keyboard)[:2] == ["Цена ↓", "Цена ↑"]
    assert [button.data for button in keyboard[0]] == ["sort:desc", "sort:asc"]


def test_the_all_products_page_has_back_and_forward_navigation() -> None:
    _, keyboard = catalog_page(
        "Все товары",
        (SHOP_PRODUCT,),
        has_next=True,
        show_sort=True,
        all_products=True,
    )

    assert _labels(keyboard) == [
        "Цена ↓",
        "Цена ↑",
        "Phone — 1 000 ₽",
        "← Назад",
        "Вперёд →",
        "Корзина",
        "Поиск",
        "← В меню",
    ]
    nav = keyboard[2]
    assert [button.data for button in nav] == ["prev", "next"]


def test_a_country_flag_and_the_card_render_from_the_product() -> None:
    assert country_flag("KZ") == "🇰🇿"
    assert country_flag("AE") == "🇦🇪"
    assert country_flag("") == ""

    text, keyboard = product_card(PRODUCT)
    assert text.splitlines()[0] == "<b>iPhone 18 Pro 512Gb Silver</b>"
    assert "Страны: 🇯🇵 Япония, 🇮🇳 Индия" in text
    assert [button.data for button in keyboard[0]] == ["co:p4:JP", "co:p4:IN"]
    assert keyboard[1][0].data == "add:p4"

    selected, selected_keyboard = product_card(PRODUCT, selected_country="IN")
    assert selected.splitlines()[0] == "<b>iPhone 18 Pro 512Gb Silver</b>"
    assert "Страна: 🇮🇳 Индия" in selected
    assert [button.data for button in selected_keyboard[0]] == ["co:p4:JP", "co:p4:IN"]
    assert selected_keyboard[1][0].data == "add:p4:IN"

    _, catalog_keyboard = catalog_page("iPhone 18 Pro", (PRODUCT,), has_next=False)
    assert "iPhone 18 Pro 512Gb Silver 🇯🇵 — 133 450 ₽" in _labels(catalog_keyboard)


def test_a_store_product_card_names_the_country_after_its_name_and_in_its_field() -> None:
    product = ShopProduct(
        "p9",
        "Apple iPad 11 A16 128Gb Blue Wi-Fi",
        "MD4A4 AB/A",
        "",
        "phones",
        Decimal("43155"),
        5,
        "RUB",
        model="iPad",
        storage="128 Гб",
        color="Blue",
        country="ОАЭ",
    )

    text, _ = product_card(product)
    lines = text.splitlines()
    assert lines == [
        "<b>Apple iPad 11 A16 128Gb Blue Wi-Fi</b>",
        "Модель: iPad",
        "Память: 128 Гб",
        "Цвет: Blue",
        "Страна: 🇦🇪 ОАЭ",
        "Артикул: <code>MD4A4 AB/A</code>",
        "Цена: <b>43 155 ₽</b>",
        "В наличии",
    ]
    _, catalog_keyboard = catalog_page("Apple iPad", (product,), has_next=False)
    assert "Apple iPad 11 A16 128Gb Blue Wi-Fi 🇦🇪 — 43 155 ₽" in _labels(catalog_keyboard)
    code_card, _ = product_card(replace(product, country="AE"))
    assert code_card.splitlines()[0] == "<b>Apple iPad 11 A16 128Gb Blue Wi-Fi</b>"
    assert "Страна: 🇦🇪 ОАЭ" in code_card


def test_the_showcase_keeps_the_store_product_country() -> None:
    item = StorefrontProduct(
        "p9", "MD4A4 AB/A", "Apple iPad 11", "phones", Decimal("43155"), 5, Decimal("30000"), "ОАЭ"
    )

    assert _storefront(item).country == "ОАЭ"


def test_a_product_card_marks_added_or_the_available_stock() -> None:
    _, keyboard = product_card(SHOP_PRODUCT, added=True)
    assert _labels(keyboard)[0] == "Добавлено"
    assert keyboard[0][0].data == "noop"

    _, limited = product_card(SHOP_PRODUCT, add_notice="Доступно 5 шт.")
    assert limited[0][0].text == "Доступно 5 шт."
    assert limited[0][0].data == "noop"


def test_the_menu_has_no_bot_title_and_contact_is_formatted_with_emoji() -> None:
    text, keyboard = main_menu(SETTINGS)
    assert text == "🛍️"
    assert "Телефоны и аксессуары" not in text
    assert "Выберите раздел" not in text
    assert _labels(keyboard) == [
        "Каталог",
        "Поиск",
        "Избранное",
        "Корзина",
        "Мои заказы",
        "Мои данные",
        "Связаться",
        "Скачать прайс",
    ]
    assert [len(row) for row in keyboard] == [2, 2, 2, 2]
    assert "upload" not in {button.data for row in keyboard for button in row}
    no_description_menu, _ = main_menu(replace(SETTINGS, description=""))
    assert no_description_menu == "🛍️"

    contact_text, contact_keyboard = contact(SETTINGS)
    assert all(
        mark in contact_text
        for mark in ("📞", "🛍️", "☎️", "💳", "🚚", "О магазине", "Телефоны и аксессуары", "СДЭК")
    )
    assert "@shop_manager" in contact_text
    assert _labels(contact_keyboard) == ["Написать @shop_manager", "← В меню"]
    link = contact_keyboard[0][0]
    assert link.url == "https://t.me/shop_manager"
    assert link.data is None


def test_the_assistant_answer_renders_markdown_as_telegram_html() -> None:
    text, _ = ai_answer("**MacBook Air** — 100 000 ₽ 🔥", ())

    assert text == "<b>MacBook Air</b> — 100 000 ₽"
    assert "**" not in text
