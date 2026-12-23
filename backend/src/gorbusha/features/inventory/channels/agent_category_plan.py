"""Planning and cards for Leo's category tools (ADR 0098 package 4)."""

from collections.abc import Mapping
from decimal import Decimal
from uuid import UUID

from pydantic import JsonValue

from gorbusha.core.agent_tools.results import PlannedEffect, ToolError, ToolErrorCode
from gorbusha.features.inventory.application.assortment import AssortmentFilters, filter_items
from gorbusha.features.inventory.application.bulk_products import BulkTarget
from gorbusha.features.inventory.application.categories import (
    MAX_NAME,
    CategoryFacts,
    StoreCategories,
)
from gorbusha.features.inventory.application.category_tree import (
    CategoryNode,
    subtree_keys,
    would_cycle,
)
from gorbusha.features.inventory.application.products import StoreProducts
from gorbusha.features.inventory.channels.agent_category_cards import ROOT_PARENT
from gorbusha.features.inventory.channels.agent_category_specs import CategoryArgs, DeleteCategory
from gorbusha.features.inventory.domain.products import AssortmentItem

_TARGETS = frozenset({"action", "name"})
_ALLOWED: Mapping[str, frozenset[str]] = {
    "create": _TARGETS | {"parent"},
    "rename": _TARGETS | {"new_name"},
    "reparent": _TARGETS | {"parent"},
    "move": _TARGETS | {"destination"},
    "markup": _TARGETS | {"markup_percent"},
    "stock": _TARGETS | {"stock"},
}


def _extra_fields(arguments: CategoryArgs) -> str:
    allowed = _ALLOWED[arguments.action]
    return ", ".join(
        name
        for name in CategoryArgs.model_fields
        if name not in allowed and getattr(arguments, name) is not None
    )


def _clean_name(value: str) -> str | None:
    clean = value.strip()
    return clean if 1 <= len(clean) <= MAX_NAME else None


def _find(categories: tuple[CategoryFacts, ...], name: str) -> CategoryFacts | None:
    key = name.strip().casefold()
    return next((item for item in categories if item.name.strip().casefold() == key), None)


def _nodes(categories: tuple[CategoryFacts, ...]) -> tuple[CategoryNode, ...]:
    return tuple(CategoryNode(item.id, item.name, item.parent_id) for item in categories)


def _parent_target(
    categories: tuple[CategoryFacts, ...], raw: str | None
) -> tuple[str, CategoryFacts | None] | ToolError:
    text = "" if raw is None else raw.strip()
    if not text:
        return "", None
    found = _find(categories, text)
    if found is None:
        return ToolError(ToolErrorCode.NOT_FOUND, {"fields": "parent"})
    return found.name, found


def _destination(
    arguments: CategoryArgs, categories: tuple[CategoryFacts, ...], source: str
) -> str | ToolError:
    if arguments.destination is None:
        return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "destination"})
    raw = arguments.destination.strip()
    if not raw:
        return ""
    found = _find(categories, raw)
    if found is None:
        return ToolError(ToolErrorCode.NOT_FOUND, {"fields": "destination"})
    if found.name.casefold() == source.casefold():
        return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "destination"})
    return found.name


def _entries(items: list[AssortmentItem]) -> list[JsonValue]:
    return [
        {
            "id": None if item.id is None else str(item.id),
            "product_id": None if item.product_id is None else str(item.product_id),
            "supply": None if item.supply is None else item.supply.sku,
        }
        for item in items
    ]


def targets(data: Mapping[str, JsonValue]) -> tuple[BulkTarget, ...]:
    """The frozen goods a category action targets."""
    raw = data.get("entries")
    if not isinstance(raw, list):
        return ()
    found: list[BulkTarget] = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        row, product = entry.get("id"), entry.get("product_id")
        found.append(
            BulkTarget(
                id=None if row in (None, "") else UUID(str(row)),
                product_id=None if product in (None, "") else UUID(str(product)),
                supply_sku=str(entry["supply"]) if entry.get("supply") else None,
            )
        )
    return tuple(found)


def target_count(planned: PlannedEffect) -> int:
    """How many goods the plan froze, for the audit event."""
    raw = planned.data.get("entries")
    return len(raw) if isinstance(raw, list) and raw else 1


def _decimal_text(value: Decimal) -> str:
    return format(value.normalize(), "f")


async def plan_edit(
    org: UUID,
    arguments: CategoryArgs,
    categories: StoreCategories,
    products: StoreProducts,
) -> PlannedEffect | ToolError:
    """Validate the action and freeze the category's current goods for bulk edits."""
    extra = _extra_fields(arguments)
    if extra:
        return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": extra})
    found = await categories.list(org)
    if arguments.action == "create":
        return _plan_create(arguments, found, org)
    source = _find(found, arguments.name)
    if source is None:
        return ToolError(ToolErrorCode.NOT_FOUND, {"fields": "name"})
    if arguments.action == "rename":
        return _plan_rename(arguments, found, org, source)
    if arguments.action == "reparent":
        return _plan_reparent(arguments, found, org, source)
    return await _plan_bulk(org, arguments, found, source, products)


def _plan_create(
    arguments: CategoryArgs, found_categories: tuple[CategoryFacts, ...], org: UUID
) -> PlannedEffect | ToolError:
    clean = _clean_name(arguments.name)
    if clean is None:
        return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "name"})
    existing = _find(found_categories, clean)
    if existing is not None:
        payload: dict[str, JsonValue] = {
            "action": "create",
            "name": existing.name,
            "goods": 0,
            "changed": False,
        }
        parent = next((item for item in found_categories if item.id == existing.parent_id), None)
        if parent is not None:
            payload["parent"] = parent.name
        return PlannedEffect((f"category:{existing.name}",), payload, org_id=org)
    target = _parent_target(found_categories, arguments.parent)
    if isinstance(target, ToolError):
        return target
    parent_name, parent = target
    payload = {"action": "create", "name": clean, "goods": 0, "changed": True}
    if parent is not None:
        payload["parent"] = parent_name
        payload["parent_id"] = str(parent.id)
    return PlannedEffect((f"category:{clean}",), payload, org_id=org)


def _plan_rename(
    arguments: CategoryArgs,
    found_categories: tuple[CategoryFacts, ...],
    org: UUID,
    source: CategoryFacts,
) -> PlannedEffect | ToolError:
    if arguments.new_name is None:
        return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "new_name"})
    clean = _clean_name(arguments.new_name)
    if clean is None:
        return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "new_name"})
    conflict = _find(found_categories, clean)
    if clean.casefold() != source.name.casefold() and conflict is not None:
        return ToolError(ToolErrorCode.CONFLICT, {"fields": "new_name"})
    return PlannedEffect(
        (f"category:{source.name}", f"category:{clean}"),
        {
            "action": "rename",
            "name": source.name,
            "new_name": clean,
            "goods": source.products,
            "changed": clean != source.name,
        },
        org_id=org,
    )


def _plan_reparent(
    arguments: CategoryArgs,
    found_categories: tuple[CategoryFacts, ...],
    org: UUID,
    source: CategoryFacts,
) -> PlannedEffect | ToolError:
    if arguments.parent is None:
        return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "parent"})
    target = _parent_target(found_categories, arguments.parent)
    if isinstance(target, ToolError):
        return target
    parent_name, parent = target
    parent_id = None if parent is None else parent.id
    if would_cycle(_nodes(found_categories), source.id, parent_id):
        return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "parent"})
    payload: dict[str, JsonValue] = {
        "action": "reparent",
        "name": source.name,
        "parent": parent_name or ROOT_PARENT,
        "changed": parent_id != source.parent_id,
    }
    if parent is not None:
        payload["parent_id"] = str(parent.id)
    return PlannedEffect((f"category:{source.name}",), payload, org_id=org)


async def _plan_bulk(
    org: UUID,
    arguments: CategoryArgs,
    found_categories: tuple[CategoryFacts, ...],
    source: CategoryFacts,
    products: StoreProducts,
) -> PlannedEffect | ToolError:
    payload = _bulk_payload(arguments, found_categories, source.name)
    if isinstance(payload, ToolError):
        return payload
    keys = subtree_keys(_nodes(found_categories), source.name)
    items = filter_items(
        await products.assortment(org), AssortmentFilters(category=source.name, category_keys=keys)
    )
    payload["entries"] = _entries(items)
    payload["goods"] = len(items)
    conflicts = [f"good:{item.id or item.product_id or item.sku}" for item in items]
    conflicts.append(f"category:{source.name}")
    destination = payload.get("destination")
    if isinstance(destination, str) and destination:
        conflicts.append(f"category:{destination}")
    return PlannedEffect(tuple(dict.fromkeys(conflicts)), payload, org_id=org)


def _bulk_payload(
    arguments: CategoryArgs, found_categories: tuple[CategoryFacts, ...], name: str
) -> dict[str, JsonValue] | ToolError:
    action = arguments.action
    if action == "move":
        destination = _destination(arguments, found_categories, name)
        if isinstance(destination, ToolError):
            return destination
        return {"action": action, "name": name, "destination": destination}
    if action == "markup":
        if arguments.markup_percent is None:
            return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "markup_percent"})
        return {
            "action": action,
            "name": name,
            "markup_percent": _decimal_text(arguments.markup_percent),
        }
    if arguments.stock is None:
        return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "stock"})
    return {"action": action, "name": name, "stock": arguments.stock}


async def plan_delete(
    org: UUID, arguments: DeleteCategory, categories: StoreCategories
) -> PlannedEffect | ToolError:
    """Validate the category and freeze its name and subtree goods count."""
    if arguments.name is None:
        return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "name"})
    found = _find(await categories.list(org), arguments.name)
    if found is None:
        return ToolError(ToolErrorCode.NOT_FOUND, {"fields": "name"})
    return PlannedEffect(
        (f"category:{found.name}",),
        {"name": found.name, "goods": found.total_products},
        org_id=org,
    )
