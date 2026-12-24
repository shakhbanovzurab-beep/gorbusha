"""Basket, checkout confirmation and manager request screens bounded for Telegram."""

from decimal import Decimal
from html import escape

from gorbusha.features.shop_bot.application.order_facts import OrderFacts
from gorbusha.features.shop_bot.application.screens import BACK
from gorbusha.features.shop_bot.contracts.bot import BotButton, BotKeyboard
from gorbusha.features.shop_bot.domain.shop import CartLine, money, status_label

CART_PAGE_SIZE = 8
PREVIEW_LINES = 8
TEXT_LIMIT = 3800


def cart(
    lines: tuple[CartLine, ...],
    total: Decimal,
    *,
    min_order: int = 0,
    notice: tuple[str, str] | None = None,
    page: int = 0,
) -> tuple[str, BotKeyboard]:
    """One bounded page of the basket; Checkout stays reachable on every page."""
    if not lines:
        return "Корзина пуста.", ((BotButton("Каталог", data="catalog"), BACK),)
    pages = max(1, (len(lines) + CART_PAGE_SIZE - 1) // CART_PAGE_SIZE)
    current = max(0, min(page, pages - 1))
    start = current * CART_PAGE_SIZE
    shown = lines[start : start + CART_PAGE_SIZE]
    title = "<b>Корзина</b>"
    if pages > 1:
        title += f" — стр. {current + 1}/{pages} · {len(lines)} поз."
    text = [title, ""]
    rows: list[list[BotButton]] = []
    page_suffix = f":{current}" if pages > 1 else ""
    for line in shown:
        text.append(
            f"{_escaped(line.name, 80)} — {money(line.price)} ₽ × {line.quantity} = "
            f"{money(line.total)} ₽"
        )
        plus = (
            BotButton(notice[1], data="noop")
            if notice is not None and notice[0] == line.id
            else BotButton("+", data=f"ci:+:{line.id}{page_suffix}")
        )
        rows.append(
            [
                BotButton("−", data=f"ci:-:{line.id}{page_suffix}"),
                BotButton(str(line.quantity), data=f"ci:+:{line.id}{page_suffix}"),
                plus,
                BotButton("×", data=f"ci:del:{line.id}{page_suffix}"),
            ]
        )
    text.extend(["", f"Итого: <b>{money(total)} ₽</b>"])
    if min_order > 0:
        text.append(f"Минимальная сумма заказа: <b>{money(Decimal(min_order))} ₽</b>")
        if total < min_order:
            text.append(f"До минимума: {money(Decimal(min_order) - total)} ₽")
    if pages > 1:
        navigation: list[BotButton] = []
        if current > 0:
            navigation.append(BotButton("← Назад", data=f"cp:{current - 1}"))
        if current < pages - 1:
            navigation.append(BotButton("Вперёд →", data=f"cp:{current + 1}"))
        if navigation:
            rows.append(navigation)
    rows.append([BotButton("Оформить", data="checkout")])
    menu_back = BotButton("← В меню", data="menu") if pages > 1 else BACK
    rows.append([BotButton("Очистить", data="clearcart"), menu_back])
    return "\n".join(text), tuple(tuple(row) for row in rows)


def confirm(  # noqa: PLR0913 — the preview names every buyer field and the basket
    name: str,
    phone: str,
    address: str,
    lines: tuple[CartLine, ...],
    total: Decimal,
    *,
    username: str = "",
) -> tuple[str, BotKeyboard]:
    """A compact request preview that keeps the confirm button available for a large basket."""
    telegram = f"@{_escaped(username, 64)}" if username else "—"
    head = [
        "<b>Проверьте заявку</b>",
        f"Имя: {_escaped(name, 100)}",
        f"Телефон: {_escaped(phone, 32)}",
        f"Telegram: {telegram}",
        f"Адрес: {_escaped(address, 300)}",
        f"Товаров: {len(lines)} поз. · {sum(line.quantity for line in lines)} шт.",
        "",
    ]
    preview = [_item_line(line.name, line.quantity, line.total) for line in lines]
    tail = ["", f"Итого: <b>{money(total)} ₽</b>"]
    text = _fit_preview(head, preview, tail)
    return text, (
        (BotButton("Подтвердить", data="place"),),
        (BotButton("Отмена", data="cancel"),),
    )


def manager_card(order: OrderFacts) -> tuple[str, BotKeyboard]:
    """The manager card with a bounded item preview for a large request."""
    telegram = f"@{_escaped(order.customer_username, 64)}" if order.customer_username else "—"
    head = [
        f"<b>Заявка {escape(order.number)}</b> — {status_label(order.status)}",
        f"Клиент: {_escaped(order.customer_name, 100)}",
        f"Telegram: {telegram}",
        f"Телефон: {_escaped(order.phone, 32)}",
    ]
    if order.address:
        head.append(f"Адрес: {_escaped(order.address, 300)}")
    if order.comment:
        head.append(f"Комментарий: {_escaped(order.comment, 200)}")
    head.extend(
        [
            f"Товаров: {len(order.items)} поз. · {sum(line.quantity for line in order.items)} шт.",
            "",
            "<b>Состав</b>",
            "",
        ]
    )
    preview = [_item_line(line.name, line.quantity, line.total) for line in order.items]
    tail = ["", f"Итого: <b>{money(order.total)} ₽</b>"]
    return _fit_preview(head, preview, tail), _manager_buttons(order)


def items_changed(order: OrderFacts) -> str:
    """What the buyer reads after the store changed the request: all of it, if it fits."""
    head = [f"Продавец изменил состав заявки <b>{escape(order.number)}</b>.", "", "<b>Состав</b>"]
    lines = [_item_line(line.name, line.quantity, line.total) for line in order.items]
    tail = ["", f"Итого: <b>{money(order.total)} ₽</b>"]
    return _fit_preview(head, lines, tail, visible=len(lines))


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


def _item_line(name: str, quantity: int, total: Decimal) -> str:
    return f"{_escaped(name, 70)} × {quantity} — {money(total)} ₽"


def _fit_preview(
    head: list[str], preview: list[str], tail: list[str], *, visible: int = PREVIEW_LINES
) -> str:
    max_visible = min(len(preview), visible)
    for count in range(max_visible, -1, -1):
        hidden = len(preview) - count
        middle = preview[:count]
        if hidden:
            middle = [*middle, f"• … и ещё {hidden} поз."]
        text = "\n".join([*head, *middle, *tail])
        if len(text) <= TEXT_LIMIT:
            return text
    return "\n".join([*head, *tail])[:TEXT_LIMIT]


def _escaped(value: str, limit: int) -> str:
    text = " ".join(value.split())
    if len(text) > limit:
        text = f"{text[: limit - 1]}…"
    return escape(text, quote=False)
