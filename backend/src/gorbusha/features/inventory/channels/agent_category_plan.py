"""Planning and cards for Leo's category tools (ADR 0098 package 4)."""

from collections.abc import Mapping
from decimal import Decimal
from uuid import UUID

from pydantic import JsonValue

from gorbusha.core.agent_tools.results import (
    PlannedEffect,
    Preview,
    ToolError,
    ToolErrorCode,
)
from gorbusha.core.kernel.errors import AppError
from gorbusha.features.inventory.application.assortment import AssortmentFilters, filter_items
from gorbusha.features.inventory.application.bulk_products import BulkTarget
from gorbusha.features.inventory.application.categories import (
    MAX_NAME,
    CategoryFacts,
    StoreCategories,
)
from gorbusha.features.inventory.application.products import StoreProducts
from gorbusha.features.inventory.channels.agent_category_specs import CategoryArgs, DeleteCategory
from gorbusha.features.inventory.channels.agent_category_words import (
    CATEGORY_WORDING,
    DELETE_WORDING,
)
from gorbusha.features.inventory.domain.products import AssortmentItem

_TARGETS = frozenset({"action", "name"})
_ALLOWED: Mapping[str, frozenset[str]] = {
    "create": _TARGETS,
    "rename": _TARGETS | {"new_name"},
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


def _find(categories: tuple[CategoryFacts, ...], name: str) -> tuple[str, int] | None:
    key = name.strip().casefold()
    for item in categories:
        if item.name.strip().casefold() == key:
            return item.name, item.products
    return None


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
    if found[0].casefold() == source.casefold():
        return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "destination"})
    return found[0]


def _entries(items: list[AssortmentItem]) -> list[JsonValue]:
    return [
        {
            "id": None if item.id is None else str(item.id),
            "product_id": None if item.product_id is None else str(item.product_id),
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
            )
        )
    return tuple(found)


def target_count(planned: PlannedEffect) -> int:
    """How many goods the plan froze, for the audit event."""
    raw = planned.data.get("entries")
    return len(raw) if isinstance(raw, list) and raw else 1


def _decimal_text(value: Decimal) -> str:
    return format(value.normalize(), "f")


def failure(error: AppError) -> tuple[ToolErrorCode, str | None]:
    """The model-facing code of a slice refusal and the field to correct."""
    if error.code == "store_category_not_found":
        return ToolErrorCode.NOT_FOUND, "name"
    if error.code == "store_category_exists":
        return ToolErrorCode.CONFLICT, "new_name"
    if error.code == "store_category_name_invalid":
        return ToolErrorCode.INVALID_ARGUMENTS, "name"
    return ToolErrorCode.FAILED, None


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
    name, count = source
    if arguments.action == "rename":
        return _plan_rename(arguments, found, org, name, count)
    return await _plan_bulk(org, arguments, found, name, products)


def _plan_create(
    arguments: CategoryArgs, found_categories: tuple[CategoryFacts, ...], org: UUID
) -> PlannedEffect | ToolError:
    clean = _clean_name(arguments.name)
    if clean is None:
        return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "name"})
    found = _find(found_categories, clean)
    name = clean if found is None else found[0]
    return PlannedEffect(
        (f"category:{name}",), {"action": "create", "name": name, "goods": 0}, org_id=org
    )


def _plan_rename(
    arguments: CategoryArgs,
    found_categories: tuple[CategoryFacts, ...],
    org: UUID,
    name: str,
    count: int,
) -> PlannedEffect | ToolError:
    if arguments.new_name is None:
        return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "new_name"})
    clean = _clean_name(arguments.new_name)
    if clean is None:
        return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "new_name"})
    if clean.casefold() != name.casefold() and _find(found_categories, clean) is not None:
        return ToolError(ToolErrorCode.CONFLICT, {"fields": "new_name"})
    return PlannedEffect(
        (f"category:{name}",),
        {"action": "rename", "name": name, "new_name": clean, "goods": count},
        org_id=org,
    )


async def _plan_bulk(
    org: UUID,
    arguments: CategoryArgs,
    found_categories: tuple[CategoryFacts, ...],
    name: str,
    products: StoreProducts,
) -> PlannedEffect | ToolError:
    payload = _bulk_payload(arguments, found_categories, name)
    if isinstance(payload, ToolError):
        return payload
    items = filter_items(await products.assortment(org), AssortmentFilters(category=name))
    payload["entries"] = _entries(items)
    payload["goods"] = len(items)
    frozen = tuple(str(item.id or item.product_id) for item in items) or (f"category:{name}",)
    return PlannedEffect(frozen, payload, org_id=org)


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


def preview_edit(planned: PlannedEffect) -> Preview:
    """The card of a category action with the values it changes."""
    action, name = str(planned.data["action"]), str(planned.data["name"])
    goods = int(str(planned.data.get("goods") or 0))
    params: dict[str, str | int] = {"action": action, "name": name}
    if action == "create":
        return Preview(CATEGORY_WORDING.key, params)
    params["goods"] = goods
    if action == "rename":
        params["new_name"] = str(planned.data["new_name"])
    elif action == "move":
        destination = str(planned.data.get("destination") or "")
        if destination:
            params["action"], params["destination"] = "move", destination
        else:
            params["action"] = "uncategorize"
    elif action == "markup":
        params["markup"] = f"{planned.data['markup_percent']}%"
    else:
        params["stock"] = int(str(planned.data["stock"]))
    return Preview(CATEGORY_WORDING.key, params)


async def plan_delete(
    org: UUID, arguments: DeleteCategory, categories: StoreCategories
) -> PlannedEffect | ToolError:
    """Validate the category and freeze its name and current goods count."""
    found = _find(await categories.list(org), arguments.name)
    if found is None:
        return ToolError(ToolErrorCode.NOT_FOUND, {"fields": "name"})
    name, count = found
    return PlannedEffect((f"category:{name}",), {"name": name, "goods": count}, org_id=org)


def preview_delete(planned: PlannedEffect) -> Preview:
    """The card of a category deletion."""
    return Preview(
        DELETE_WORDING.key,
        {"name": str(planned.data["name"]), "goods": int(str(planned.data["goods"]))},
    )
