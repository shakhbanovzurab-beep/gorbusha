"""Applies a planned batch of category deletions in the caller's transaction."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.agent_tools.results import ToolErrorCode
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.category_products import count_categories
from gorbusha.features.inventory.application.category_tree import CategoryNode, key_of, subtree_ids
from gorbusha.features.inventory.application.supply_rows import refile_supply_goods
from gorbusha.features.inventory.infrastructure.records import StoreProduct, StoreProductCategory


@dataclass(frozen=True, slots=True)
class _Batch:
    """The transaction and moment shared by one batch's root deletions."""

    session: AsyncSession
    org_id: UUID
    now: datetime
    # Сколько товаров витрины в каждой категории до удаления, вместе с товарами поставщиков.
    counts: Mapping[str, int]


@dataclass(frozen=True, slots=True)
class CategoryDeleteOutcome:
    """What one requested category became."""

    name: str
    goods: int
    code: str | None = None
    covered_by: str | None = None


def _entries(entries: Sequence[Mapping[str, object]]) -> list[tuple[str, str | None]]:
    return [
        (
            str(entry.get("name") or ""),
            None if entry.get("covered_by") is None else str(entry["covered_by"]),
        )
        for entry in entries
    ]


async def _load(session: AsyncSession, org_id: UUID) -> list[StoreProductCategory]:
    return list(
        await session.scalars(
            select(StoreProductCategory)
            .where(StoreProductCategory.org_id == org_id)
            .order_by(StoreProductCategory.name, StoreProductCategory.id)
        )
    )


async def _delete_root(
    batch: _Batch,
    key: str,
    name: str,
    nodes: tuple[CategoryNode, ...],
    rows: list[StoreProductCategory],
) -> tuple[CategoryDeleteOutcome, tuple[CategoryNode, ...], list[StoreProductCategory]]:
    """Delete one selected root category's subtree and return its outcome and remaining tree."""
    row = next((item for item in rows if key_of(item.name) == key), None)
    if row is None:
        return CategoryDeleteOutcome(name, 0, ToolErrorCode.NOT_FOUND.value), nodes, rows
    removed = subtree_ids(nodes, row.id)
    subtree_rows = [item for item in rows if item.id in removed]
    keys = tuple(sorted({key_of(item.name) for item in subtree_rows}))
    await batch.session.execute(
        update(StoreProduct)
        .where(
            StoreProduct.org_id == batch.org_id,
            func.lower(func.trim(StoreProduct.category)).in_(keys),
        )
        .values(category="", updated_at=batch.now)
    )
    await refile_supply_goods(batch.session, batch.org_id, keys, None, batch.now)
    await batch.session.execute(
        delete(StoreProductCategory).where(
            StoreProductCategory.org_id == batch.org_id,
            StoreProductCategory.id.in_(tuple(removed)),
        )
    )
    kept_nodes = tuple(node for node in nodes if node.id not in removed)
    kept_rows = [item for item in rows if item.id not in removed]
    return (
        CategoryDeleteOutcome(row.name, sum(batch.counts.get(item, 0) for item in keys)),
        kept_nodes,
        kept_rows,
    )


def _outcome_of(
    name: str, cover: str | None, results: Mapping[str, CategoryDeleteOutcome]
) -> CategoryDeleteOutcome:
    if cover is None:
        return results.get(
            key_of(name), CategoryDeleteOutcome(name, 0, ToolErrorCode.NOT_FOUND.value)
        )
    root = results.get(key_of(cover))
    if root is not None and root.code is None:
        return CategoryDeleteOutcome(name, 0, None, cover)
    code = root.code if root is not None else ToolErrorCode.NOT_FOUND.value
    return CategoryDeleteOutcome(name, 0, code, cover)


async def delete_many(
    session: AsyncSession,
    org_id: UUID,
    entries: Sequence[Mapping[str, object]],
    now: datetime,
    ports: PortDirectory,
) -> tuple[CategoryDeleteOutcome, ...]:
    """Delete the planned categories once, recording every requested object's outcome."""
    requested = _entries(entries)
    rows = await _load(session, org_id)
    nodes = tuple(CategoryNode(row.id, row.name, row.parent_id) for row in rows)
    results: dict[str, CategoryDeleteOutcome] = {}
    counts, _ = await count_categories(session, ports, org_id)
    batch = _Batch(session, org_id, now, counts)
    for name, cover in requested:
        if cover is None:
            outcome, nodes, rows = await _delete_root(batch, key_of(name), name, nodes, rows)
            results[key_of(name)] = outcome
    outcomes = tuple(_outcome_of(name, cover, results) for name, cover in requested)
    await session.flush()
    return outcomes
