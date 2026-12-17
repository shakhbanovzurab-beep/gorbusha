"""Planning and preview of a bulk category deletion (one card for the whole batch)."""

from collections.abc import Mapping, Sequence
from uuid import UUID

from pydantic import JsonValue

from gorbusha.core.agent_tools.results import PlannedEffect, Preview, ToolError, ToolErrorCode
from gorbusha.features.inventory.application.categories import (
    MAX_NAME,
    CategoryFacts,
    StoreCategories,
)
from gorbusha.features.inventory.application.category_tree import CategoryNode, subtree_ids
from gorbusha.features.inventory.channels.agent_category_bulk_words import (
    DELETE_CATEGORIES_WORDING,
)
from gorbusha.features.inventory.channels.agent_category_specs import DeleteCategory


def _clean(value: str) -> str | None:
    name = value.strip()
    return name if 1 <= len(name) <= MAX_NAME else None


def _cleaned_names(raw: Sequence[str]) -> list[str] | None:
    cleaned: list[str] = []
    seen: set[str] = set()
    for value in raw:
        name = _clean(value)
        if name is None:
            return None
        key = name.casefold()
        if key not in seen:
            seen.add(key)
            cleaned.append(name)
    return cleaned or None


def _covered_by(
    fact: CategoryFacts, by_id: Mapping[UUID, CategoryFacts], selected: frozenset[UUID]
) -> str | None:
    parent = None if fact.parent_id is None else by_id.get(fact.parent_id)
    while parent is not None:
        if parent.id in selected:
            return parent.name
        parent = None if parent.parent_id is None else by_id.get(parent.parent_id)
    return None


def _chosen(
    cleaned: Sequence[str], found: Sequence[CategoryFacts]
) -> tuple[list[CategoryFacts], dict[UUID, CategoryFacts]] | None:
    by_key = {item.name.casefold(): item for item in found}
    by_id = {item.id: item for item in found}
    chosen = [by_key[key] for key in (name.casefold() for name in cleaned) if key in by_key]
    return (chosen, by_id) if len(chosen) == len(cleaned) else None


def _total_goods(
    chosen: Sequence[CategoryFacts],
    found: Sequence[CategoryFacts],
    by_id: Mapping[UUID, CategoryFacts],
) -> int:
    nodes = tuple(CategoryNode(item.id, item.name, item.parent_id, item.products) for item in found)
    selected = frozenset(item.id for item in chosen)
    covered = {fact.id for fact in chosen if _covered_by(fact, by_id, selected)}
    ids: set[UUID] = set()
    for fact in chosen:
        if fact.id not in covered:
            ids.update(subtree_ids(nodes, fact.id))
    return sum(item.products for item in found if item.id in ids)


def _entries(
    chosen: Sequence[CategoryFacts],
    by_id: Mapping[UUID, CategoryFacts],
    selected: frozenset[UUID],
) -> list[JsonValue]:
    return [
        {
            "name": fact.name,
            "goods": fact.total_products,
            "covered_by": _covered_by(fact, by_id, selected),
        }
        for fact in chosen
    ]


async def plan_delete_many(
    org: UUID, arguments: DeleteCategory, categories: StoreCategories
) -> PlannedEffect | ToolError:
    """Validate every named category and freeze its subtree and the unique goods count."""
    cleaned = _cleaned_names(arguments.names or [])
    if cleaned is None:
        return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "names"})
    found = await categories.list(org)
    picked = _chosen(cleaned, found)
    if picked is None:
        return ToolError(ToolErrorCode.NOT_FOUND, {"fields": "names"})
    chosen, by_id = picked
    selected = frozenset(item.id for item in chosen)
    data: dict[str, JsonValue] = {
        "bulk": True,
        "names": [item.name for item in chosen],
        "entries": _entries(chosen, by_id, selected),
        "goods": _total_goods(chosen, found, by_id),
        "count": len(chosen),
    }
    return PlannedEffect(tuple(f"category:{item.name}" for item in chosen), data, org_id=org)


def preview_delete_many(planned: PlannedEffect) -> Preview:
    """The whole batch on one card: how many categories, how many goods and their names."""
    raw = planned.data.get("names")
    listed = "\n".join(str(name) for name in raw) if isinstance(raw, list) else ""
    return Preview(
        DELETE_CATEGORIES_WORDING.key,
        {
            "count": int(str(planned.data.get("count") or 0)),
            "goods": int(str(planned.data.get("goods") or 0)),
            "names": listed,
        },
    )
