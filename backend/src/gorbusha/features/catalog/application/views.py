"""A member's saved catalogue filters and order (G1.6b)."""

from dataclasses import dataclass
from http import HTTPStatus
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.infrastructure.records import CatalogView


@dataclass(frozen=True, slots=True)
class SavedViewFacts:
    """A saved view as the toolbar lists it."""

    id: UUID
    name: str
    filters: dict[str, Any]
    sort: dict[str, Any]
    system: bool


@dataclass(frozen=True, slots=True)
class SavedViewDraft:
    """What creating a view sends."""

    name: str
    filters: dict[str, Any]
    sort: dict[str, Any]


class SavedViews:
    """Lists, creates and deletes a member's saved views."""

    def __init__(self, transactions: HomeTransactions) -> None:
        self._transactions = transactions

    async def list(self, home: Home, org_id: UUID, user_id: UUID) -> tuple[SavedViewFacts, ...]:
        """The member's views, system ones first and then by name."""
        async with self._transactions.begin(
            TenancyScope(home, user_id, org_id), read_only=True
        ) as session:
            rows = await session.scalars(
                select(CatalogView)
                .where(CatalogView.org_id == org_id, CatalogView.user_id == user_id)
                .order_by(CatalogView.system.desc(), CatalogView.name)
            )
            return tuple(_facts(row) for row in rows)

    async def create(
        self, home: Home, org_id: UUID, user_id: UUID, draft: SavedViewDraft
    ) -> SavedViewFacts:
        """Create a view unique by name for this member."""
        name = " ".join(draft.name.split())
        if not 1 <= len(name) <= 120:
            raise AppError("view_name_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        row = CatalogView(
            id=new_id(),
            org_id=org_id,
            user_id=user_id,
            name=name,
            filters=draft.filters,
            sort=draft.sort,
        )
        try:
            async with self._transactions.begin(TenancyScope(home, user_id, org_id)) as session:
                session.add(row)
                await session.flush()
        except IntegrityError as error:
            raise AppError("view_exists", HTTPStatus.CONFLICT) from error
        return _facts(row)

    async def delete(self, home: Home, org_id: UUID, user_id: UUID, view_id: UUID) -> None:
        """Delete the member's view; another member's view is not found."""
        async with self._transactions.begin(TenancyScope(home, user_id, org_id)) as session:
            removed = await session.scalar(
                delete(CatalogView)
                .where(
                    CatalogView.id == view_id,
                    CatalogView.org_id == org_id,
                    CatalogView.user_id == user_id,
                )
                .returning(CatalogView.id)
            )
            if removed is None:
                raise AppError("view_not_found", HTTPStatus.NOT_FOUND)


def _facts(row: CatalogView) -> SavedViewFacts:
    return SavedViewFacts(
        id=row.id,
        name=row.name,
        filters=dict(row.filters),
        sort=dict(row.sort),
        system=row.system,
    )
