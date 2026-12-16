"""The store's product categories and the ones imported with its goods (2026-12-08)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.inventory.infrastructure.records import StoreProduct, StoreProductCategory

MAX_NAME = 120


@dataclass(frozen=True, slots=True)
class CategoryFacts:
    """A category and how many products currently carry it."""

    name: str
    products: int


def _clean_name(name: str) -> str:
    clean = name.strip()
    if not 1 <= len(clean) <= MAX_NAME:
        raise AppError("store_category_name_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    return clean


class StoreCategories:
    """Reads the categories used by products and the stored empty ones; edits them."""

    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    async def list(self, org_id: UUID) -> tuple[CategoryFacts, ...]:
        """Every category of the store, with the products filed into it."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            counts = (
                await session.execute(
                    select(StoreProduct.category, func.count())
                    .where(StoreProduct.org_id == org_id, StoreProduct.category != "")
                    .group_by(StoreProduct.category)
                )
            ).all()
            stored = list(
                await session.scalars(
                    select(StoreProductCategory.name).where(StoreProductCategory.org_id == org_id)
                )
            )
        merged: dict[str, CategoryFacts] = {}
        for raw_name, raw_count in counts:
            name = str(raw_name).strip()
            if not name:
                continue
            key = name.casefold()
            known = merged.get(key)
            merged[key] = (
                CategoryFacts(name, int(raw_count))
                if known is None
                else CategoryFacts(known.name, known.products + int(raw_count))
            )
        for raw_name in stored:
            name = str(raw_name).strip()
            if name:
                merged.setdefault(name.casefold(), CategoryFacts(name, 0))
        return tuple(sorted(merged.values(), key=lambda item: item.name.casefold()))

    async def create(self, org_id: UUID, name: str) -> CategoryFacts:
        """Add a category the store can file products into; an existing one returns its name."""
        clean = _clean_name(name)
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            found = await session.scalar(
                select(StoreProductCategory).where(
                    StoreProductCategory.org_id == org_id,
                    func.lower(StoreProductCategory.name) == clean.casefold(),
                )
            )
            if found is not None:
                return CategoryFacts(found.name, 0)
            used = await session.execute(
                select(StoreProduct.category, func.count())
                .where(StoreProduct.org_id == org_id, StoreProduct.category != "")
                .group_by(StoreProduct.category)
            )
            products = 0
            for raw_name, raw_count in used:
                existing = str(raw_name).strip()
                if existing and existing.casefold() == clean.casefold():
                    clean, products = existing, int(raw_count)
                    break
            row = StoreProductCategory(
                id=new_id(),
                org_id=org_id,
                name=clean,
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            await session.flush()
        return CategoryFacts(row.name, products)

    async def rename(self, org_id: UUID, name: str, new_name: str) -> CategoryFacts:
        """Rename a category for every product in it and keep the new empty one."""
        old = _clean_name(name)
        clean = _clean_name(new_name)
        old_key, new_key = old.casefold(), clean.casefold()
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            stored = list(
                await session.scalars(
                    select(StoreProductCategory).where(StoreProductCategory.org_id == org_id)
                )
            )
            matching = [row for row in stored if row.name.strip().casefold() == old_key]
            used = await _used_categories(session, org_id)
            _check_rename(stored, used, old_key, new_key)
            result = await session.execute(
                update(StoreProduct)
                .where(
                    StoreProduct.org_id == org_id,
                    func.lower(func.trim(StoreProduct.category)) == old_key,
                )
                .values(category=clean, updated_at=now)
                .returning(StoreProduct.id)
            )
            moved = len(result.all())
            await _store_renamed(session, matching, org_id, clean, now)
            await session.flush()
        return CategoryFacts(clean, moved)

    async def delete(self, org_id: UUID, name: str) -> int:
        """Delete a category and move its products to «Без категории»."""
        key = _clean_name(name).casefold()
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            stored = list(
                await session.scalars(
                    select(StoreProductCategory).where(StoreProductCategory.org_id == org_id)
                )
            )
            matching = [row for row in stored if row.name.strip().casefold() == key]
            result = await session.execute(
                update(StoreProduct)
                .where(
                    StoreProduct.org_id == org_id,
                    func.lower(func.trim(StoreProduct.category)) == key,
                )
                .values(category="", updated_at=now)
                .returning(StoreProduct.id)
            )
            moved = len(result.all())
            if not matching and moved == 0:
                raise AppError("store_category_not_found", HTTPStatus.NOT_FOUND)
            for row in matching:
                await session.delete(row)
            await session.flush()
        return moved


async def _used_categories(session: AsyncSession, org_id: UUID) -> list[str]:
    names = await session.scalars(
        select(StoreProduct.category)
        .where(StoreProduct.org_id == org_id, StoreProduct.category != "")
        .distinct()
    )
    return [str(name).strip() for name in names if str(name).strip()]


def _has_category(stored: list[StoreProductCategory], used: list[str], key: str) -> bool:
    return any(row.name.strip().casefold() == key for row in stored) or any(
        item.casefold() == key for item in used
    )


def _check_rename(
    stored: list[StoreProductCategory], used: list[str], old_key: str, new_key: str
) -> None:
    if not _has_category(stored, used, old_key):
        raise AppError("store_category_not_found", HTTPStatus.NOT_FOUND)
    if new_key != old_key and _has_category(stored, used, new_key):
        raise AppError("store_category_exists", HTTPStatus.CONFLICT)


async def _store_renamed(
    session: AsyncSession,
    matching: list[StoreProductCategory],
    org_id: UUID,
    clean: str,
    now: datetime,
) -> None:
    for extra in matching[1:]:
        await session.delete(extra)
    if len(matching) > 1:
        await session.flush()
    if matching:
        matching[0].name = clean
        matching[0].updated_at = now
        return
    session.add(
        StoreProductCategory(
            id=new_id(),
            org_id=org_id,
            name=clean,
            created_at=now,
            updated_at=now,
        )
    )


__all__ = ["MAX_NAME", "CategoryFacts", "StoreCategories"]
