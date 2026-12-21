"""Telegram product card text and keyboard for the showcase."""

from html import escape

from gorbusha.features.shop_bot.application.catalog import ShopProduct
from gorbusha.features.shop_bot.contracts.bot import BotButton
from gorbusha.features.shop_bot.domain.countries import country_code, country_flag, country_name
from gorbusha.features.shop_bot.domain.shop import money


def product_button_label(product: ShopProduct, *, limit: int = 64) -> str:
    """The product button label: its name with a country flag and price within Telegram's limit."""
    current = product.country
    if not current and len(product.countries) == 1:
        current = product.countries[0]
    flag = country_flag(country_code(current))
    tail = f" {flag}" if flag else ""
    suffix = f" — {money(product.price)} ₽"
    room = limit - len(suffix) - len(tail)
    name = product.name
    if room > 0 and len(name) > room:
        name = f"{name[: room - 1]}…"
    label = f"{name}{tail}{suffix}"
    return label if len(label) <= limit else label[:limit]


def card_lines(product: ShopProduct, selected_country: str | None) -> list[str]:
    lines = [f"<b>{escape(product.name)}</b>"]
    if product.brand:
        lines.append(escape(product.brand))
    if product.model:
        lines.append(f"Модель: {escape(product.model)}")
    if product.storage:
        lines.append(f"Память: {escape(product.storage)}")
    if product.color:
        lines.append(f"Цвет: {escape(product.color)}")
    lines.extend(_country_lines(product, selected_country))
    if product.sku:
        lines.append(f"Артикул: <code>{escape(product.sku)}</code>")
    lines.append(f"Цена: <b>{money(product.price)} ₽</b>")
    lines.append("В наличии" if product.stock > 0 else "Нет в наличии")
    return lines


def _country_lines(product: ShopProduct, selected_country: str | None) -> list[str]:
    if selected_country:
        return [f"Страна: {_country_text(selected_country)}"]
    if len(product.countries) == 1:
        return [f"Страна: {_country_text(product.countries[0])}"]
    if product.countries:
        flags = ", ".join(_country_text(code) for code in product.countries)
        return [f"Страны: {flags}"]
    if product.country:
        return [f"Страна: {_country_text(product.country)}"]
    return []


def _country_text(value: str) -> str:
    return f"{country_flag(country_code(value))} {escape(country_name(value))}".strip()


def card_rows(  # noqa: PLR0913 — the card display switches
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
