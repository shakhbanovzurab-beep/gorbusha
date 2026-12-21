"""Telegram HTML screens of the public showcase; pure text and keyboards."""

from html import escape
from typing import Final

from gorbusha.features.shop_bot.application.ai_text import telegram_text
from gorbusha.features.shop_bot.application.catalog import ShopProduct
from gorbusha.features.shop_bot.application.orders import OrderFacts
from gorbusha.features.shop_bot.application.product_card import card_lines, card_rows
from gorbusha.features.shop_bot.application.settings import SettingsFacts
from gorbusha.features.shop_bot.contracts.bot import BotButton, BotKeyboard
from gorbusha.features.shop_bot.domain.countries import country_flag as _domain_country_flag
from gorbusha.features.shop_bot.domain.shop import (
    money,
    status_label,
)

BACK: Final = BotButton("← Назад", data="menu")
ORDER_ACCEPTED_KEYBOARD: Final = ((BotButton("В меню", data="menu"),),)


def categories(
    categories: tuple[str, ...],
    *,
    prefix: str = "fam",
    title: str = "Каталог",
    prompt: str = "Выберите категорию:",
) -> tuple[str, BotKeyboard]:
    rows: list[list[BotButton]] = []
    items = categories
    for index in range(0, len(items), 2):
        row = [
            BotButton(item[:60], data=f"{prefix}:{offset}")
            for offset, item in enumerate(items[index : index + 2], start=index)
        ]
        rows.append(row)
    rows.append([BotButton("Все товары", data="all"), BACK])
    rows.append([BotButton("Поиск", data="search"), BotButton("Корзина", data="cart")])
    return f"<b>{title}</b>\n\n{prompt}", tuple(tuple(row) for row in rows)


def catalog_page(  # noqa: PLR0913 — the screen names every switch of the catalogue
    title: str,
    products: tuple[ShopProduct, ...],
    *,
    has_next: bool,
    show_categories: bool = True,
    show_sort: bool = False,
    all_products: bool = False,
    empty: str = "В этой категории пока нет товаров.",
) -> tuple[str, BotKeyboard]:
    if not products:
        return empty, (
            (BotButton("← Каталог", data="catalog"),),
            (BotButton("Поиск", data="search"),),
        )
    rows: list[list[BotButton]] = []
    if show_sort:
        rows.append(
            [
                BotButton("Цена ↓", data="sort:desc"),
                BotButton("Цена ↑", data="sort:asc"),
            ]
        )
    for product in products:
        label = f"{product.name} — {money(product.price)} ₽"
        rows.append([BotButton(label[:64], data=f"p:{product.ref}")])
    navigation: list[BotButton] = []
    if all_products:
        navigation.append(BotButton("← Назад", data="prev"))
    elif show_categories:
        navigation.append(BotButton("Категории", data="catalog"))
    if has_next:
        navigation.append(BotButton("Вперёд →" if all_products else "Ещё →", data="next"))
    if navigation:
        rows.append(navigation)
    menu_back = BotButton("← В меню", data="menu") if all_products else BACK
    rows.append(
        [
            BotButton("Корзина", data="cart"),
            BotButton("Поиск", data="search"),
            menu_back,
        ]
    )
    return f"<b>{escape(title)}</b>", tuple(tuple(row) for row in rows)


def country_flag(code: str) -> str:
    """The regional-indicator flag of a two-letter code; an empty string otherwise."""
    return _domain_country_flag(code)


def product_card(  # noqa: PLR0913 — the card display switches
    product: ShopProduct,
    *,
    favorite: bool = False,
    added: bool = False,
    add_notice: str | None = None,
    selected_country: str | None = None,
    back: str = "catalog",
) -> tuple[str, BotKeyboard]:
    lines = card_lines(product, selected_country)
    rows = card_rows(
        product,
        favorite=favorite,
        added=added,
        add_notice=add_notice,
        selected_country=selected_country,
        back=back,
    )
    return "\n".join(lines), tuple(tuple(row) for row in rows)


def favorites(products: tuple[ShopProduct, ...]) -> tuple[str, BotKeyboard]:
    if not products:
        return "В избранном пока пусто. Откройте товар и нажмите «В избранное».", (
            (BotButton("← Каталог", data="catalog"),),
        )
    rows: list[list[BotButton]] = []
    rows.extend(
        [
            [
                BotButton(
                    f"{product.name} — {money(product.price)} ₽"[:64], data=f"p:{product.ref}"
                ),
                BotButton("×", data=f"fav:-:{product.ref}"),
            ]
            for product in products
        ]
    )
    rows.append([BotButton("← Каталог", data="catalog")])
    return "<b>Избранное</b>", tuple(tuple(row) for row in rows)


def ask_name() -> tuple[str, BotKeyboard]:
    return "Как вас зовут?", ((BotButton("Отмена", data="cancel"),),)


def ask_username() -> tuple[str, BotKeyboard]:
    return (
        "Укажите ваш Telegram username (например, @ivan).",
        ((BotButton("Отмена", data="cancel"),),),
    )


def ask_phone() -> tuple[str, BotKeyboard]:
    return (
        "Напишите номер телефона сообщением — например, +7 999 123-45-67.",
        ((BotButton("Отмена", data="cancel"),),),
    )


def ask_address() -> tuple[str, BotKeyboard]:
    return (
        "Укажите адрес доставки или напишите «самовывоз».",
        ((BotButton("Отмена", data="cancel"),),),
    )


def ai_consent() -> tuple[str, BotKeyboard]:
    return (
        "Ассистент поможет подобрать товар. Для ответа текст запроса уходит внешнему "
        "AI-провайдеру; имя и телефон не отправляются.",
        (
            (BotButton("Согласен", data="ai:yes"),),
            (BotButton("Отмена", data="menu"),),
        ),
    )


def ai_answer(answer: str, products: tuple[ShopProduct, ...]) -> tuple[str, BotKeyboard]:
    rows = [
        [BotButton(f"{item.name} — {money(item.price)} ₽"[:64], data=f"p:{item.ref}")]
        for item in products[:5]
    ]
    rows.append([BotButton("Корзина", data="cart"), BACK])
    return telegram_text(answer), tuple(tuple(row) for row in rows)


def order_accepted(order: OrderFacts) -> str:
    return (
        f"Заявка <b>{escape(order.number)}</b> принята.\n"
        "Менеджер свяжется с вами для подтверждения."
    )


def customer_orders(orders: tuple[OrderFacts, ...]) -> str:
    if not orders:
        return "У вас ещё нет заявок."
    lines = ["<b>Мои заказы</b>", ""]
    lines.extend(
        [
            f"{escape(order.number)} — {status_label(order.status)} — {money(order.total)} ₽"
            for order in orders
        ]
    )
    return "\n".join(lines)


def contact(settings: SettingsFacts) -> tuple[str, BotKeyboard]:
    lines = ["📞 <b>Связаться с нами</b>"]
    if settings.description:
        lines.extend(["", f"🛍️ <b>О магазине:</b> {escape(settings.description)}"])
    if settings.contact_phone:
        lines.extend(["", f"☎️ <b>Телефон:</b> {escape(settings.contact_phone)}"])
    if settings.manager_username:
        lines.extend(["", f"💬 <b>Telegram:</b> @{escape(settings.manager_username)}"])
    if settings.payment_terms:
        lines.extend(["", f"💳 <b>Оплата:</b> {escape(settings.payment_terms)}"])
    if settings.delivery_terms:
        lines.extend(["", f"🚚 <b>Доставка:</b> {escape(settings.delivery_terms)}"])
    if len(lines) == 1:
        lines.extend(["", "📭 Контакты пока не заполнены."])
    rows: list[list[BotButton]] = []
    if settings.manager_username:
        rows.append(
            [
                BotButton(
                    f"Написать @{settings.manager_username}"[:64],
                    url=f"https://t.me/{settings.manager_username}",
                )
            ]
        )
    rows.append([BotButton("← В меню", data="menu")])
    return "\n".join(lines), tuple(tuple(row) for row in rows)


def status_message(order: OrderFacts) -> str:
    return (
        f"Заявка <b>{escape(order.number)}</b>: {status_label(order.status)}.\n"
        f"Сумма: {money(order.total)} ₽"
    )
