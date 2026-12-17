"""The store's platform category tree in the Telegram showcase."""

from collections.abc import Iterable, Sequence
from html import escape
from uuid import UUID

from gorbusha.features.inventory.contracts.assortment import StorefrontCategory
from gorbusha.features.shop_bot.application.catalog import ShopProduct
from gorbusha.features.shop_bot.contracts.bot import BotButton, BotKeyboard
from gorbusha.features.shop_bot.domain.shop import money


def find_category(
    categories: Sequence[StorefrontCategory], category_id: str
) -> StorefrontCategory | None:
    """The platform category with this id, or None when it was deleted."""
    try:
        wanted = UUID(category_id)
    except ValueError:
        return None
    return next((item for item in categories if item.id == wanted), None)


def subtree_names(categories: Sequence[StorefrontCategory], root_name: str) -> frozenset[str]:
    """Case-insensitive names of a category and all of its descendants."""
    key = root_name.strip().casefold()
    parents = _parents(categories)
    found = {item.id for item in categories if item.name.strip().casefold() == key}
    if not found:
        return frozenset({key})
    grew = True
    while grew:
        grew = False
        for item in categories:
            if parents.get(item.id) in found and item.id not in found:
                found.add(item.id)
                grew = True
    names = {item.name.strip().casefold() for item in categories if item.id in found}
    return frozenset({key, *names})


def store_categories_screen(
    categories: Sequence[StorefrontCategory],
) -> tuple[str, BotKeyboard]:
    """The root categories of the store's platform tree."""
    parents = _parents(categories)
    roots = _sorted(item for item in categories if parents.get(item.id) is None)
    nested = {parent for parent in parents.values() if parent is not None}
    rows = _category_rows(roots, nested)
    rows.append([BotButton("Все товары", data="all"), BotButton("← Назад", data="menu")])
    rows.append([BotButton("Поиск", data="search"), BotButton("Корзина", data="cart")])
    return "<b>Категории</b>\n\nВыберите категорию:", tuple(tuple(row) for row in rows)


def store_category_screen(
    category: StorefrontCategory,
    categories: Sequence[StorefrontCategory],
    products: tuple[ShopProduct, ...],
    *,
    has_next: bool,
) -> tuple[str, BotKeyboard]:
    """One category: its subcategories, or the products of a leaf category."""
    parents = _parents(categories)
    nested = {parent for parent in parents.values() if parent is not None}
    children = _sorted(
        item
        for item in categories
        if item.id != category.id and parents.get(item.id) == category.id
    )
    lines = [f"<b>{escape(category.name)}</b>"]
    if children:
        rows = _category_rows(children, nested)
        lines.extend(["", "Подкатегории:"])
    else:
        rows = _leaf_rows(products, has_next=has_next)
        if not products:
            lines.extend(["", "В этой категории пока нет товаров."])
    parent_id = parents.get(category.id)
    back = f"cat:{parent_id}" if parent_id is not None else "catalog"
    rows.append(
        [
            BotButton("Корзина", data="cart"),
            BotButton("Поиск", data="search"),
            BotButton("← Назад", data=back),
        ]
    )
    return "\n".join(lines), tuple(tuple(row) for row in rows)


def _leaf_rows(products: tuple[ShopProduct, ...], *, has_next: bool) -> list[list[BotButton]]:
    rows: list[list[BotButton]] = []
    if products:
        rows.append([BotButton("Цена ↓", data="sort:desc"), BotButton("Цена ↑", data="sort:asc")])
    for product in products:
        label = f"{product.name} — {money(product.price)} ₽"[:64]
        rows.append([BotButton(label, data=f"p:{product.ref}")])
    if has_next:
        rows.append([BotButton("Ещё →", data="next")])
    return rows


def category_has_children(categories: Sequence[StorefrontCategory], category_id: UUID) -> bool:
    """Whether the platform category has nested subcategories."""
    return any(item.parent_id == category_id for item in categories)


def _parents(categories: Sequence[StorefrontCategory]) -> dict[UUID, UUID | None]:
    by_id = {item.id: item for item in categories}
    parents: dict[UUID, UUID | None] = {}
    for item in categories:
        seen = {item.id}
        parent = item.parent_id
        valid = True
        while parent is not None:
            if parent in seen or parent not in by_id:
                valid = False
                break
            seen.add(parent)
            parent = by_id[parent].parent_id
        parents[item.id] = item.parent_id if valid else None
    return parents


def _sorted(items: Iterable[StorefrontCategory]) -> tuple[StorefrontCategory, ...]:
    return tuple(sorted(items, key=lambda item: (item.name.casefold(), str(item.id))))


def _category_rows(
    categories: Sequence[StorefrontCategory], nested: set[UUID]
) -> list[list[BotButton]]:
    buttons = [
        BotButton(
            f"{item.name[:60]} ▸" if item.id in nested else item.name[:60],
            data=f"cat:{item.id}",
        )
        for item in categories
    ]
    return [buttons[index : index + 2] for index in range(0, len(buttons), 2)]
