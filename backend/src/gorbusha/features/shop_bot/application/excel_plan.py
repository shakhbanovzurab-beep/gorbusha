"""Checking selected workbook rows against the live catalogue and basket."""

from dataclasses import dataclass, field
from decimal import Decimal
from html import escape

from gorbusha.features.shop_bot.application.brands import brand_of
from gorbusha.features.shop_bot.application.catalog import ShopProduct
from gorbusha.features.shop_bot.application.excel_import import ImportRow
from gorbusha.features.shop_bot.domain.shop import money


@dataclass(slots=True)
class ProductIndex:
    by_sku: dict[str, list[ShopProduct]] = field(default_factory=dict)
    by_name: dict[str, list[ShopProduct]] = field(default_factory=dict)


@dataclass(slots=True)
class PlanState:
    existing: dict[str, int]
    planned: dict[str, int] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class PlanResult:
    chosen: tuple[tuple[ShopProduct, int], ...]
    warnings: tuple[str, ...]
    errors: tuple[str, ...]


def plan_import(
    rows: tuple[ImportRow, ...],
    products: tuple[ShopProduct, ...],
    existing: dict[str, int],
) -> PlanResult:
    index = _build_index(products)
    state = PlanState(dict(existing))
    chosen: list[tuple[ShopProduct, int]] = []
    for row in rows:
        item = _plan_row(row, index, state)
        if item is not None:
            chosen.append(item)
    return PlanResult(tuple(chosen), tuple(state.warnings), tuple(state.errors))


def _build_index(products: tuple[ShopProduct, ...]) -> ProductIndex:
    index = ProductIndex()
    for product in products:
        sku = _norm(product.sku)
        if sku:
            index.by_sku.setdefault(sku, []).append(product)
        index.by_name.setdefault(_norm(product.name), []).append(product)
    return index


def _plan_row(
    row: ImportRow, index: ProductIndex, state: PlanState
) -> tuple[ShopProduct, int] | None:
    label = f"Лист «{escape(short_text(row.sheet, 40))}», строка {row.row}"
    if row.problem is not None:
        state.errors.append(f"{label}: {escape(row.problem)}")
        return None
    product = _find_product(row, index)
    if product is None:
        title = short_text(row.name or row.sku or "—")
        state.errors.append(f"{label}: товар «{escape(title)}» не найден в актуальном каталоге.")
        return None
    if product.stock <= 0:
        state.errors.append(f"{label}: «{escape(short_text(product.name))}» нет в наличии.")
        return None
    in_cart = state.existing.get(product.ref, 0)
    already = in_cart + state.planned.get(product.ref, 0)
    available = max(0, product.stock - already)
    requested = row.quantity or 0
    if requested > available:
        suffix = f" (в корзине уже {in_cart} шт.)" if in_cart else ""
        state.errors.append(
            f"{label}: «{escape(short_text(product.name))}» — доступно {available} шт.{suffix}"
        )
        return None
    if row.price is not None and abs(row.price - product.price) > Decimal("0.01"):
        state.warnings.append(
            f"{label}: цена «{escape(short_text(product.name))}» изменилась с {money(row.price)} ₽ "
            f"на {money(product.price)} ₽ — будет добавлено по актуальной цене."
        )
    state.planned[product.ref] = already + requested - in_cart
    return product, requested


def short_text(value: str, limit: int = 120) -> str:
    """A bounded raw label before HTML escaping, so a report line stays small."""
    text = " ".join(value.split())
    return text if len(text) <= limit else f"{text[: limit - 1]}…"


def _find_product(row: ImportRow, index: ProductIndex) -> ShopProduct | None:
    sku = _norm(row.sku)
    name = _norm(row.name)
    by_sku = index.by_sku.get(sku, []) if sku else []
    if by_sku:
        return _pick(by_sku, name, row, sku)
    if not name:
        return None
    by_name = index.by_name.get(name, [])
    if len(by_name) <= 1:
        return by_name[0] if by_name else None
    return _narrow(by_name, row, sku)


def _pick(candidates: list[ShopProduct], name: str, row: ImportRow, sku: str) -> ShopProduct | None:
    if len(candidates) == 1:
        return candidates[0]
    if name:
        same = [item for item in candidates if _norm(item.name) == name]
        if len(same) == 1:
            return same[0]
        if same:
            return _narrow(same, row, sku)
    return _narrow(candidates, row, sku)


def _narrow(candidates: list[ShopProduct], row: ImportRow, sku: str) -> ShopProduct | None:
    brand = _norm(row.brand)
    if brand:
        narrowed = [item for item in candidates if _norm(brand_of(item)) == brand]
        if len(narrowed) == 1:
            return narrowed[0]
    if sku:
        narrowed = [item for item in candidates if _norm(item.sku) == sku]
        if len(narrowed) == 1:
            return narrowed[0]
    return None


def _norm(value: str) -> str:
    return " ".join(value.strip().casefold().split())
