"""How a change of the store's goods is frozen for its card (ADR 0098 package 4)."""

from uuid import UUID

from pydantic import JsonValue

from gorbusha.features.inventory.channels.agent_specs import GoodChange
from gorbusha.features.inventory.domain.products import AssortmentItem

MANUAL = "manual"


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
    if change.retail_price is not None:
        entry["retail_price"] = str(change.retail_price)
        parts.append(f"retail {item.retail_price} → {change.retail_price}")
    if change.stock is not None:
        entry["adjustment"] = adjustment(item, change.stock)
        parts.append(f"stock {item.stock} → {change.stock}")
    if change.category is not None:
        clean = change.category.strip()
        if len(clean) > 120:
            raise ValueError
        entry["new_category"] = clean
        parts.append(f"category {item.category or 'none'} → {clean or 'none'}")
    return entry, f"{item.name}: " + "; ".join(parts)


def targets_for(action: str, entries: list[JsonValue]) -> tuple[str, ...]:
    """Stable conflict keys of the goods, categories and SKUs this change touches."""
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
        elif action == "remove":
            keys.append(f"good:{raw}")
    if action == "markup":
        keys.append("markup")
    return tuple(dict.fromkeys(keys)) or (action,)
