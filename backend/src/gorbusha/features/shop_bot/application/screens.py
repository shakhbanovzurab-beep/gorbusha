"""Telegram HTML screens of the public showcase; pure text and keyboards."""

from decimal import Decimal
from html import escape
from typing import Final

from gorbusha.features.shop_bot.application.ai_text import telegram_text
from gorbusha.features.shop_bot.application.catalog import ShopProduct
from gorbusha.features.shop_bot.application.orders import OrderFacts
from gorbusha.features.shop_bot.application.settings import SettingsFacts
from gorbusha.features.shop_bot.contracts.bot import BotButton, BotKeyboard
from gorbusha.features.shop_bot.domain.shop import (
    CartLine,
    money,
    status_label,
)

BACK: Final = BotButton("← Назад", data="menu")


def main_menu(settings: SettingsFacts) -> tuple[str, BotKeyboard]:
    text = escape(settings.description) if settings.description else "🛍️"
    keyboard = (
        (BotButton("Каталог", data="catalog"), BotButton("Поиск", data="search")),
        (BotButton("Избранное", data="favorites"), BotButton("Корзина", data="cart")),
        (BotButton("Мои заказы", data="orders"), BotButton("Связаться", data="contact")),
        (BotButton("Мои данные", data="profile"),),
    )
    return text, keyboard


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
    if show_categories:
        navigation.append(BotButton("Категории", data="catalog"))
    if has_next:
        navigation.append(BotButton("Ещё →", data="next"))
    if navigation:
        rows.append(navigation)
    rows.append(
        [
            BotButton("Корзина", data="cart"),
            BotButton("Поиск", data="search"),
            BACK,
        ]
    )
    return f"<b>{escape(title)}</b>", tuple(tuple(row) for row in rows)


def country_flag(code: str) -> str:
    """The regional-indicator flag of a two-letter code; an empty string otherwise."""
    value = code.strip().upper()
    if len(value) != 2 or not value.isalpha():
        return ""
    return "".join(chr(0x1F1E6 + ord(letter) - ord("A")) for letter in value)


def product_card(  # noqa: PLR0913 — the card display switches
    product: ShopProduct,
    *,
    favorite: bool = False,
    added: bool = False,
    add_notice: str | None = None,
    selected_country: str | None = None,
    back: str = "catalog",
) -> tuple[str, BotKeyboard]:
    lines = _card_lines(product, selected_country)
    rows = _card_rows(
        product,
        favorite=favorite,
        added=added,
        add_notice=add_notice,
        selected_country=selected_country,
        back=back,
    )
    return "\n".join(lines), tuple(tuple(row) for row in rows)


def _card_lines(product: ShopProduct, selected_country: str | None) -> list[str]:
    lines = [f"<b>{escape(product.name)}</b>"]
    if product.brand:
        lines.append(escape(product.brand))
    if product.model:
        lines.append(f"Модель: {escape(product.model)}")
    if product.storage:
        lines.append(f"Память: {escape(product.storage)}")
    if product.color:
        lines.append(f"Цвет: {escape(product.color)}")
    if selected_country:
        lines.append(f"Страна: {country_flag(selected_country)} {escape(selected_country)}")
    elif product.countries:
        flags = ", ".join(f"{country_flag(code)} {escape(code)}" for code in product.countries)
        lines.append(f"Страны: {flags}")
    elif product.country:
        lines.append(f"Страна: {country_flag(product.country)} {escape(product.country)}")
    if product.sku:
        lines.append(f"Артикул: <code>{escape(product.sku)}</code>")
    lines.append(f"Цена: <b>{money(product.price)} ₽</b>")
    lines.append("В наличии" if product.stock > 0 else "Нет в наличии")
    return lines


def _card_rows(  # noqa: PLR0913 — the card display switches
    product: ShopProduct,
    *,
    favorite: bool,
    added: bool,
    add_notice: str | None,
    selected_country: str | None,
    back: str,
) -> list[list[BotButton]]:
    rows: list[list[BotButton]] = []
    if len(product.countries) > 1:
        rows.append(
            [
                BotButton(
                    f"{country_flag(code)} {escape(code)}",
                    data=f"co:{product.ref}:{code}",
                )
                for code in product.countries
            ]
        )
    if product.stock > 0 or add_notice:
        suffix = f":{selected_country}" if selected_country else ""
        label = add_notice or ("Добавлено" if added else "В корзину")
        rows.append(
            [
                BotButton(
                    label,
                    data="noop" if added or add_notice else f"add:{product.ref}{suffix}",
                )
            ]
        )
    if favorite:
        rows.append([BotButton("В избранном", data=f"fav:-:{product.ref}")])
    else:
        rows.append([BotButton("В избранное", data=f"fav:+:{product.ref}")])
    rows.append([BotButton("← Назад", data=back)])
    return rows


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


def cart(
    lines: tuple[CartLine, ...],
    total: Decimal,
    *,
    min_order: int = 0,
    notice: tuple[str, str] | None = None,
) -> tuple[str, BotKeyboard]:
    if not lines:
        return "Корзина пуста.", ((BotButton("Каталог", data="catalog"), BACK),)
    text = ["<b>Корзина</b>", ""]
    rows: list[list[BotButton]] = []
    for line in lines:
        text.append(
            f"{escape(line.name)} — {money(line.price)} ₽ × {line.quantity} = {money(line.total)} ₽"
        )
        plus = (
            BotButton(notice[1], data="noop")
            if notice is not None and notice[0] == line.id
            else BotButton("+", data=f"ci:+:{line.id}")
        )
        rows.append(
            [
                BotButton("−", data=f"ci:-:{line.id}"),
                BotButton(str(line.quantity), data=f"ci:+:{line.id}"),
                plus,
                BotButton("×", data=f"ci:del:{line.id}"),
            ]
        )
    text.extend(["", f"Итого: <b>{money(total)} ₽</b>"])
    if min_order > 0:
        text.append(f"Минимальная сумма заказа: <b>{money(Decimal(min_order))} ₽</b>")
        if total < min_order:
            text.append(f"До минимума: {money(Decimal(min_order) - total)} ₽")
    rows.append([BotButton("Оформить", data="checkout")])
    rows.append([BotButton("Очистить", data="clearcart"), BACK])
    return "\n".join(text), tuple(tuple(row) for row in rows)


def ask_name() -> tuple[str, BotKeyboard]:
    return "Как вас зовут?", ((BotButton("Отмена", data="cancel"),),)


def ask_phone() -> tuple[str, BotKeyboard]:
    return (
        "Напишите номер телефона сообщением — например, +7 999 123-45-67.",
        (
            (BotButton("📱 Поделиться номером", request_contact=True),),
            (BotButton("Отмена", data="cancel"),),
        ),
    )


def ask_address() -> tuple[str, BotKeyboard]:
    return (
        "Укажите адрес доставки или напишите «самовывоз».",
        ((BotButton("Отмена", data="cancel"),),),
    )


def confirm(
    name: str, phone: str, address: str, lines: tuple[CartLine, ...], total: Decimal
) -> tuple[str, BotKeyboard]:
    text = [
        "<b>Проверьте заявку</b>",
        f"Имя: {escape(name)}",
        f"Телефон: {escape(phone)}",
        f"Адрес: {escape(address)}",
        "",
    ]
    text.extend(
        [f"{escape(line.name)} × {line.quantity} — {money(line.total)} ₽" for line in lines]
    )
    text.extend(["", f"Итого: <b>{money(total)} ₽</b>"])
    return "\n".join(text), (
        (BotButton("Подтвердить", data="place"),),
        (BotButton("Отмена", data="cancel"),),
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
    if settings.contact_phone:
        lines.extend(["", f"☎️ <b>Телефон:</b> {escape(settings.contact_phone)}"])
    if settings.payment_terms:
        lines.extend(["", f"💳 <b>Оплата:</b> {escape(settings.payment_terms)}"])
    if settings.delivery_terms:
        lines.extend(["", f"🚚 <b>Доставка:</b> {escape(settings.delivery_terms)}"])
    if len(lines) == 1:
        lines.extend(["", "📭 Контакты пока не заполнены."])
    return "\n".join(lines), ((BotButton("← В меню", data="menu"),),)


def manager_card(order: OrderFacts) -> tuple[str, BotKeyboard]:
    text = [
        f"<b>Заявка {escape(order.number)}</b> — {status_label(order.status)}",
        f"Клиент: {escape(order.customer_name)}",
        f"Телефон: {escape(order.phone)}",
    ]
    if order.address:
        text.append(f"Адрес: {escape(order.address)}")
    if order.comment:
        text.append(f"Комментарий: {escape(order.comment)}")
    text.extend(["", "<b>Состав</b>"])
    text.extend(
        [f"{escape(line.name)} × {line.quantity} — {money(line.total)} ₽" for line in order.items]
    )
    text.extend(["", f"Итого: <b>{money(order.total)} ₽</b>"])
    return "\n".join(text), _manager_buttons(order)


def _manager_buttons(order: OrderFacts) -> BotKeyboard:
    actions = {
        "new": ("Подтвердить", "confirmed"),
        "confirmed": ("Собрано", "packed"),
        "packed": ("Отправлено", "shipped"),
        "shipped": ("Завершено", "done"),
    }
    action = actions.get(order.status)
    if action is None:
        return ()
    row = [BotButton(action[0], data=f"m:{order.id}:{action[1]}")]
    row.append(BotButton("Отменить", data=f"m:{order.id}:cancelled"))
    return (tuple(row),)


def status_message(order: OrderFacts) -> str:
    return (
        f"Заявка <b>{escape(order.number)}</b>: {status_label(order.status)}.\n"
        f"Сумма: {money(order.total)} ₽"
    )
