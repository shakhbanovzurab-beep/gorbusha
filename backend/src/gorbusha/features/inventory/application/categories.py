"""The store's product categories and the ones imported with its goods (2026-12-08)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import func, select

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.inventory.infrastructure.records import (
    StoreProduct,
    StoreProductCategory,
)

MAX_NAME = 120


@dataclass(frozen=True, slots=True)
class CategoryFacts:
    """A category and how many products currently carry it."""

    name: str
    products: int


class StoreCategories:
    """Reads the union of stored and imported categories; creates a stored one."""

    def __init__(self, transactions: HomeTransactions) -> None:
        self._transactions = transactions

    async def list(self, home: Home, org_id: UUID) -> tuple[CategoryFacts, ...]:
        """Every category of the store, with the products filed into it."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=org_id), read_only=True
        ) as session:
            used = dict(
                (str(name).strip(), int(count))
                for name, count in (
                    await session.execute(
                        select(StoreProduct.category, func.count())
                        .where(StoreProduct.org_id == org_id, StoreProduct.category != "")
                        .group_by(StoreProduct.category)
                    )
                )
            )
            stored = list(
                await session.scalars(
                    select(StoreProductCategory.name).where(StoreProductCategory.org_id == org_id)
                )
            )
        merged: dict[str, CategoryFacts] = {}
        for name, count in used.items():
            merged[name.casefold()] = CategoryFacts(name, count)
        for name in stored:
            merged.setdefault(name.casefold(), CategoryFacts(name, 0))
        return tuple(sorted(merged.values(), key=lambda item: item.name.casefold()))

    async def create(self, home: Home, org_id: UUID, name: str) -> CategoryFacts:
        """Add a category the store can file products into; a repeat returns the same name."""
        clean = name.strip()
        if not 1 <= len(clean) <= MAX_NAME:
            raise AppError("store_category_name_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        now = datetime.now(UTC)
        async with self._transactions.begin(TenancyScope(home, org_id=org_id)) as session:
            found = await session.scalar(
                select(StoreProductCategory).where(
                    StoreProductCategory.org_id == org_id,
                    func.lower(StoreProductCategory.name) == clean.casefold(),
                )
            )
            if found is None:
                found = StoreProductCategory(
                    id=new_id(),
                    org_id=org_id,
                    name=clean,
                    created_at=now,
                    updated_at=now,
                )
                session.add(found)
                await session.flush()
        return CategoryFacts(found.name, 0)


__all__ = ["MAX_NAME", "CategoryFacts", "StoreCategories"]
