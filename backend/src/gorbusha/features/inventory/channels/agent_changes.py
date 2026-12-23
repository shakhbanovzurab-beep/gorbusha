"""How a change of the store's goods is frozen for its card (ADR 0098 package 4)."""

from collections.abc import Sequence
from decimal import Decimal
from uuid import UUID

from pydantic import JsonValue

from gorbusha.core.agent_tools.results import ToolError, ToolErrorCode
from gorbusha.features.inventory.application.assortment import AssortmentTotals
from gorbusha.features.inventory.application.bulk_products import BulkTarget
from gorbusha.features.inventory.application.markup import MarkupFacts
from gorbusha.features.inventory.channels.agent_specs import (
    Good,
    GoodChange,
    Goods,
    RemoveGoods,
)
from gorbusha.features.inventory.domain.products import AssortmentItem, ManualDraft

MANUAL = "manual"


class MissingTargetsError(LookupError):
    """Targets of `inventory.edit` that are not visible goods in the store."""

    def __init__(self, missing: tuple[str, ...]) -> None:
        super().__init__()
        self.missing = missing

    def tool_error(self) -> ToolError:
        """The typed refusal naming the missing ids, capped for the model's context."""
        shown = "; ".join(self.missing[:10])
        if len(self.missing) > 10:
            shown += f"; and {len(self.missing) - 10} more"
        return ToolError(ToolErrorCode.NOT_FOUND, {"fields": "changes", "missing": shown})


def good_model(item: AssortmentItem) -> Good:
    """One good as the model's read tool lists it."""
    return Good(
        id=item.id, product_id=item.product_id, sku=item.sku, name=item.name,
        supplier=item.supplier_name, source=item.source, category=item.category,
        purchase_price=item.purchase_price, retail_price=item.retail_price,
        stock=item.stock, sold=item.sold,
    )  # fmt: skip


def goods_model(
    items: Sequence[AssortmentItem],
    totals: AssortmentTotals,
    markup: MarkupFacts,
    *,
    next_cursor: str | None = None,
    compact: bool = False,
) -> Goods:
    """The list as the model reads it, with the size and value of everything that matched."""
    return Goods(
        goods=[] if compact else [good_model(item) for item in items],
        compact="\n".join(f"{item.sku}\t{item.name}" for item in items) if compact else None,
        total=totals.count, units=totals.units, purchase_value=totals.purchase_value,
        retail_value=totals.retail_value, next_cursor=next_cursor,
        markup_kind=markup.kind, markup_value=markup.value,
    )  # fmt: skip


def manual_draft(entry: dict[str, JsonValue]) -> ManualDraft:
    """A manual item frozen in a write plan, back as its domain draft."""

    def money(name: str) -> Decimal | None:
        value = entry.get(name)
        return None if value is None else Decimal(str(value))

    return ManualDraft(
        sku=str(entry["sku"]), name=str(entry["name"]),
        supplier_name=str(entry.get("supplier_name") or ""),
        category=str(entry.get("category") or ""),
        purchase_price=money("purchase_price"), retail_price=money("retail_price"),
        stock=int(str(entry.get("stock") or 0)),
    )  # fmt: skip


def adjustment(item: AssortmentItem, stock: int) -> int:
    """The correction that leaves `stock` units on hand."""
    if item.source == MANUAL:
        return stock + item.sold
    return stock - item.purchased + item.sold


def target_of(
    change: GoodChange,
    bought: dict[UUID, AssortmentItem],
    manual: dict[UUID, AssortmentItem],
) -> AssortmentItem:
    """The good a change names: a bought one by product, a manual one by row."""
    if change.retail_price is None and change.stock is None and change.category is None:
        raise ValueError
    item = bought.get(change.product_id) if change.product_id is not None else None
    if item is None and change.product_id is None and change.id is not None:
        item = manual.get(change.id)
    if item is None:
        raise LookupError
    return item


def edit_entry(item: AssortmentItem, change: GoodChange) -> tuple[JsonValue, JsonValue]:
    """The frozen change of one good and its card line."""
    entry: dict[str, JsonValue] = {
        "row": None if item.id is None else str(item.id),
        "product_id": None if item.product_id is None else str(item.product_id),
        "category": item.category,
    }
    parts = []
    changes: list[bool] = []
    if change.retail_price is not None:
        entry["retail_price"] = str(change.retail_price)
        changes.append(item.retail_price != change.retail_price)
        parts.append(f"retail {item.retail_price} → {change.retail_price}")
    if change.stock is not None:
        entry["adjustment"] = adjustment(item, change.stock)
        changes.append(item.stock != change.stock)
        parts.append(f"stock {item.stock} → {change.stock}")
    if change.category is not None:
        clean = change.category.strip()
        if len(clean) > 120:
            raise ValueError
        entry["new_category"] = clean
        changes.append(item.category.strip() != clean)
        parts.append(f"category {item.category or 'none'} → {clean or 'none'}")
    entry["changed"] = any(changes)
    return entry, f"{item.name}: " + "; ".join(parts)


def target_label(index: int, change: GoodChange) -> str:
    """How a missing change names its place in the input and the target it asked for."""
    if change.product_id is not None:
        return f"changes[{index}] product_id={change.product_id}"
    if change.id is not None:
        return f"changes[{index}] id={change.id}"
    return f"changes[{index}] has no product_id or id"


def edit_plan(
    goods: Sequence[AssortmentItem], changes: Sequence[GoodChange]
) -> tuple[list[JsonValue], list[JsonValue]]:
    """Freeze edit changes, naming every missing target instead of failing blindly."""
    bought = {item.product_id: item for item in goods if item.product_id is not None}
    manual = {item.id: item for item in goods if item.source == MANUAL and item.id is not None}
    entries: list[JsonValue] = []
    lines: list[JsonValue] = []
    missing: list[str] = []
    for index, change in enumerate(changes):
        try:
            item = target_of(change, bought, manual)
        except LookupError:
            missing.append(target_label(index, change))
            continue
        entry, line = edit_entry(item, change)
        entries.append(entry)
        lines.append(line)
    if missing:
        raise MissingTargetsError(tuple(missing))
    return entries, lines


def remove_entry(item: AssortmentItem) -> dict[str, JsonValue]:
    """One frozen target of a removal: its row, or the bought product it hides."""
    return {
        "row": None if item.id is None else str(item.id),
        "product_id": None if item.product_id is None else str(item.product_id),
    }


def removal_targets(entries: list[JsonValue]) -> tuple[BulkTarget, ...]:
    """The targets of a removal plan, including legacy plans that kept only row ids."""
    targets: list[BulkTarget] = []
    for raw in entries:
        if isinstance(raw, dict):
            row, product = raw.get("row"), raw.get("product_id")
            targets.append(
                BulkTarget(
                    id=None if row in (None, "") else UUID(str(row)),
                    product_id=None if product in (None, "") else UUID(str(product)),
                )
            )
        elif isinstance(raw, str) and raw:
            targets.append(BulkTarget(id=UUID(raw)))
    return tuple(targets)


def removal_plan(
    goods: tuple[AssortmentItem, ...], arguments: RemoveGoods
) -> tuple[list[JsonValue], list[JsonValue]]:
    """Freeze the goods a removal names, or every visible good at once."""
    if arguments.all:
        if not goods:
            raise LookupError
        return [remove_entry(item) for item in goods], []
    rows = {item.id: item for item in goods if item.id is not None}
    ids = arguments.ids or ()
    if any(row not in rows for row in ids):
        raise LookupError
    selected = [rows[row] for row in ids]
    return [remove_entry(item) for item in selected], [item.name for item in selected]


def _removal_keys(entries: list[JsonValue]) -> tuple[str, ...]:
    keys: list[str] = []
    for raw in entries:
        row = raw.get("row") or raw.get("product_id") if isinstance(raw, dict) else raw
        if row:
            keys.append(f"good:{row}")
    return tuple(dict.fromkeys(keys)) or ("remove",)


def targets_for(action: str, entries: list[JsonValue]) -> tuple[str, ...]:
    """Stable conflict keys of the goods, categories and SKUs this change touches."""
    if action == "remove":
        return _removal_keys(entries)
    keys: list[str] = []
    for raw in entries:
        if action == "edit" and isinstance(raw, dict):
            row = raw.get("row") or raw.get("product_id")
            if row:
                keys.append(f"good:{row}")
            old = str(raw.get("category") or "")
            keys.append(f"category:{old}")
            new = raw.get("new_category")
            if new is not None:
                keys.append(f"category:{new}")
        elif action == "add" and isinstance(raw, dict):
            keys.append(f"sku:{raw.get('sku', '')}")
    if action == "markup":
        keys.append("markup")
    return tuple(dict.fromkeys(keys)) or (action,)
