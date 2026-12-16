"""The store's product categories and the ones imported with its goods (2026-12-08)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.inventory.application.category_tree import (
    CategoryNode,
    key_of,
    subtree_ids,
    subtree_keys,
    totals,
    would_cycle,
)
from gorbusha.features.inventory.infrastructure.records import StoreProduct, StoreProductCategory

MAX_NAME = 120

type CategoryRows = list[StoreProductCategory]


@dataclass(frozen=True, slots=True)
class CategoryFacts:
    """A category, its place in the tree and how many products it holds."""

    id: UUID
    name: str
    parent_id: UUID | None
    products: int
    total_products: int


def _clean_name(name: str) -> str:
    clean = name.strip()
    if not 1 <= len(clean) <= MAX_NAME:
        raise AppError("store_category_name_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    return clean


def _nodes(
    rows: Sequence[StoreProductCategory], counts: dict[str, int]
) -> tuple[CategoryNode, ...]:
    return tuple(
        CategoryNode(row.id, row.name, row.parent_id, counts.get(key_of(row.name), 0))
        for row in rows
    )


class StoreCategories:
    """Reads the categories used by products and the stored empty ones; edits the tree."""

    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    async def list(self, org_id: UUID) -> tuple[CategoryFacts, ...]:
        """Every category of the store with its direct and subtree product counts."""
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            rows, counts = await self._load(session, org_id, now, materialize=True)
        return self._facts(rows, counts)

    async def create(self, org_id: UUID, name: str, parent_id: UUID | None = None) -> CategoryFacts:
        """Add a category under a parent; an existing name returns that category."""
        clean = _clean_name(name)
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            rows, _ = await self._load(session, org_id, now, materialize=True)
            parent = _parent(rows, parent_id)
            parent_key = None if parent is None else parent.id
            found = _find(rows, clean)
            if found is not None:
                if found.parent_id != parent_key:
                    raise AppError("store_category_exists", HTTPStatus.CONFLICT)
                return await self._snapshot(session, org_id, found.name, now)
            row = StoreProductCategory(
                id=new_id(),
                org_id=org_id,
                name=clean,
                parent_id=parent_key,
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            await session.flush()
            return await self._snapshot(session, org_id, row.name, now)

    async def rename(self, org_id: UUID, name: str, new_name: str) -> CategoryFacts:
        """Rename a category for its products and keep its parent and children."""
        old = _clean_name(name)
        clean = _clean_name(new_name)
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            rows, _ = await self._load(session, org_id, now, materialize=True)
            row = _find(rows, old)
            if row is None:
                raise AppError("store_category_not_found", HTTPStatus.NOT_FOUND)
            conflict = _find(rows, clean)
            if conflict is not None and conflict.id != row.id:
                raise AppError("store_category_exists", HTTPStatus.CONFLICT)
            await _rename_products(session, org_id, key_of(row.name), clean, now)
            row.name = clean
            row.updated_at = now
            await session.flush()
            return await self._snapshot(session, org_id, clean, now)

    async def move(self, org_id: UUID, name: str, parent_id: UUID | None) -> CategoryFacts:
        """Nest a category under another one, or return it to the top level with null."""
        clean = _clean_name(name)
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            rows, _ = await self._load(session, org_id, now, materialize=True)
            row = _find(rows, clean)
            if row is None:
                raise AppError("store_category_not_found", HTTPStatus.NOT_FOUND)
            if row.parent_id == parent_id:
                return await self._snapshot(session, org_id, row.name, now)
            parent = _parent(rows, parent_id)
            nodes = _nodes(rows, {})
            if parent is not None and would_cycle(nodes, row.id, parent.id):
                raise AppError("store_category_move_into_itself", HTTPStatus.CONFLICT)
            row.parent_id = None if parent is None else parent.id
            row.updated_at = now
            await session.flush()
            return await self._snapshot(session, org_id, row.name, now)

    async def delete(self, org_id: UUID, name: str) -> int:
        """Delete a category and its subcategories, returning their products to uncategorized."""
        key = _clean_name(name).casefold()
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            rows, _ = await self._load(session, org_id, now, materialize=True)
            row = _find(rows, key)
            if row is None:
                raise AppError("store_category_not_found", HTTPStatus.NOT_FOUND)
            nodes = _nodes(rows, {})
            removed = subtree_ids(nodes, row.id)
            keys = tuple(sorted({key_of(item.name) for item in rows if item.id in removed}))
            result = await session.execute(
                update(StoreProduct)
                .where(
                    StoreProduct.org_id == org_id,
                    func.lower(func.trim(StoreProduct.category)).in_(keys),
                )
                .values(category="", updated_at=now)
                .returning(StoreProduct.id)
            )
            moved = len(result.all())
            await session.execute(
                delete(StoreProductCategory).where(
                    StoreProductCategory.org_id == org_id,
                    StoreProductCategory.id.in_(tuple(removed)),
                )
            )
            await session.flush()
        return moved

    async def subtree_keys(self, org_id: UUID, name: str) -> frozenset[str]:
        """Case-insensitive category names in the subtree of `name`."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            rows = list(
                await session.scalars(
                    select(StoreProductCategory).where(StoreProductCategory.org_id == org_id)
                )
            )
        return subtree_keys(_nodes(rows, {}), name)

    async def _load(
        self,
        session: AsyncSession,
        org_id: UUID,
        now: datetime,
        *,
        materialize: bool,
    ) -> tuple[CategoryRows, dict[str, int]]:
        rows = list(
            await session.scalars(
                select(StoreProductCategory)
                .where(StoreProductCategory.org_id == org_id)
                .order_by(StoreProductCategory.name, StoreProductCategory.id)
            )
        )
        raw = (
            await session.execute(
                select(StoreProduct.category, func.count())
                .where(StoreProduct.org_id == org_id, StoreProduct.category != "")
                .group_by(StoreProduct.category)
            )
        ).all()
        counts: dict[str, int] = {}
        display: dict[str, str] = {}
        for value, count in raw:
            name = str(value).strip()
            if not name:
                continue
            key = key_of(name)
            counts[key] = counts.get(key, 0) + int(count)
            display.setdefault(key, name)
        if materialize:
            known = {key_of(row.name) for row in rows}
            added = []
            for key in sorted(display):
                if key in known:
                    continue
                added.append(
                    StoreProductCategory(
                        id=new_id(),
                        org_id=org_id,
                        name=display[key][:MAX_NAME],
                        created_at=now,
                        updated_at=now,
                    )
                )
            if added:
                session.add_all(added)
                await session.flush()
                rows.extend(added)
        return rows, counts

    async def _snapshot(
        self, session: AsyncSession, org_id: UUID, name: str, now: datetime
    ) -> CategoryFacts:
        rows, counts = await self._load(session, org_id, now, materialize=False)
        for fact in self._facts(rows, counts):
            if key_of(fact.name) == key_of(name):
                return fact
        raise AppError("store_category_not_found", HTTPStatus.NOT_FOUND)

    @staticmethod
    def _facts(
        rows: Sequence[StoreProductCategory], counts: dict[str, int]
    ) -> tuple[CategoryFacts, ...]:
        nodes = _nodes(rows, counts)
        total = totals(nodes)
        facts = [
            CategoryFacts(node.id, node.name, node.parent_id, node.products, total[node.id])
            for node in nodes
        ]
        return tuple(sorted(facts, key=lambda item: (item.name.casefold(), str(item.id))))


def _find(rows: Sequence[StoreProductCategory], name: str) -> StoreProductCategory | None:
    key = key_of(name)
    return next((row for row in rows if key_of(row.name) == key), None)


def _parent(
    rows: Sequence[StoreProductCategory], parent_id: UUID | None
) -> StoreProductCategory | None:
    if parent_id is None:
        return None
    parent = next((row for row in rows if row.id == parent_id), None)
    if parent is None:
        raise AppError("store_category_parent_not_found", HTTPStatus.NOT_FOUND)
    return parent


async def _rename_products(
    session: AsyncSession, org_id: UUID, old_key: str, clean: str, now: datetime
) -> None:
    await session.execute(
        update(StoreProduct)
        .where(
            StoreProduct.org_id == org_id,
            func.lower(func.trim(StoreProduct.category)) == old_key,
        )
        .values(category=clean, updated_at=now)
    )


__all__ = ["MAX_NAME", "CategoryFacts", "StoreCategories"]
