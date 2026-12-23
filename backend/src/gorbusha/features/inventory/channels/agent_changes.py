"""How a change of the store's goods is frozen for its card (ADR 0098 package 4)."""

from collections.abc import Sequence
from decimal import Decimal
from uuid import UUID

from pydantic import JsonValue

from gorbusha.core.agent_tools.results import ToolError, ToolErrorCode
from gorbusha.features.inventory.application.bulk_products import BulkTarget
from gorbusha.features.inventory.channels.agent_specs import GoodChange, RemoveGoods
from gorbusha.features.inventory.domain.positions import SUPPLY
from gorbusha.features.inventory.domain.products import AssortmentItem, ManualDraft, own_units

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
    """The correction that leaves `stock` units on hand; a supplier's units are not on hand."""
    if item.supply is not None:
        return item.stock_adjustment + stock - item.supply.balance
    if item.source == MANUAL:
        return stock + item.sold
    return stock - item.purchased + item.sold


def target_of(
    change: GoodChange,
    bought: dict[UUID, AssortmentItem],
    manual: dict[UUID, AssortmentItem],
    supplied: dict[str, AssortmentItem],
) -> AssortmentItem:
    """The good a change names: a bought one by product, a manual one by row, a supplier's
    one by its SKU."""
    if change.retail_price is None and change.stock is None and change.category is None:
        raise ValueError
    item = bought.get(change.product_id) if change.product_id is not None else None
    if item is None and change.product_id is None and change.id is not None:
        item = manual.get(change.id)
    if item is None and change.supply_sku is not None:
        item = supplied.get(change.supply_sku)
        if item is not None and change.stock is not None:
            raise ValueError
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
    if item.id is None and item.product_id is None:
        entry["supply"] = item.sku
    parts = []
    changes: list[bool] = []
    if change.retail_price is not None:
        entry["retail_price"] = str(change.retail_price)
        changes.append(item.retail_price != change.retail_price)
        parts.append(f"retail {item.retail_price} → {change.retail_price}")
    if change.stock is not None:
        entry["adjustment"] = adjustment(item, change.stock)
        changes.append(own_units(item) != change.stock)
        parts.append(f"stock {own_units(item)} → {change.stock}")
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
    if change.supply_sku is not None:
        return f"changes[{index}] supply_sku={change.supply_sku}"
    return f"changes[{index}] has no product_id, id or supply_sku"


def edit_plan(
    goods: Sequence[AssortmentItem], changes: Sequence[GoodChange]
) -> tuple[list[JsonValue], list[JsonValue]]:
    """Freeze edit changes, naming every missing target instead of failing blindly."""
    bought = {item.product_id: item for item in goods if item.product_id is not None}
    manual = {item.id: item for item in goods if item.source == MANUAL and item.id is not None}
    supplied = {item.sku: item for item in goods if item.source == SUPPLY}
    entries: list[JsonValue] = []
    lines: list[JsonValue] = []
    missing: list[str] = []
    for index, change in enumerate(changes):
        try:
            item = target_of(change, bought, manual, supplied)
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
    """Freeze the goods a removal names, or every good of the store at once.

    The suppliers' goods are not the store's: they leave with the broadcast's own switch.
    """
    if arguments.all:
        goods = tuple(item for item in goods if item.source != SUPPLY)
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
            row = raw.get("row") or raw.get("product_id") or raw.get("supply")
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
