"""The account's calendar categories: names and colours a planner chooses (G8.5 upgrade)."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.calendar.infrastructure.records import CalendarCategory

COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")
DEFAULT_CATEGORIES = (
    ("Рабочие встречи", "#2563EB"),
    ("Видеоконференции", "#7C3AED"),
    ("Важные задачи", "#DC2626"),
    ("Личные события", "#16A34A"),
    ("Деловые переговоры", "#EA580C"),
    ("Напоминания", "#CA8A04"),
)


@dataclass(frozen=True, slots=True)
class CategoryFacts:
    id: UUID
    name: str
    color: str
    position: int


class CalendarCategories:
    """The account's categories, with the default set made on first use."""

    def __init__(self, transactions: HomeTransactions) -> None:
        self._transactions = transactions

    async def list(self, home: Home, account_id: UUID) -> tuple[CategoryFacts, ...]:
        """The account's categories, in their order; the defaults on the first call."""
        async with self._transactions.begin(
            TenancyScope(home, org_id=account_id), read_only=True
        ) as session:
            rows = list(
                await session.scalars(
                    select(CalendarCategory)
                    .where(CalendarCategory.account_id == account_id)
                    .order_by(CalendarCategory.position, CalendarCategory.name)
                )
            )
        if rows:
            return tuple(_facts(row) for row in rows)
        try:
            async with self._transactions.begin(
                TenancyScope(home, org_id=account_id)
            ) as session:
                taken = await session.scalar(
                    select(func.count())
                    .select_from(CalendarCategory)
                    .where(CalendarCategory.account_id == account_id)
                )
                if not taken:
                    now = datetime.now(UTC)
                    for position, (name, color) in enumerate(DEFAULT_CATEGORIES):
                        session.add(
                            CalendarCategory(
                                id=new_id(), account_id=account_id, name=name, color=color,
                                position=position, created_at=now,
                            )
                        )  # fmt: skip
                    await session.flush()
        except IntegrityError:
            # Another first request made the defaults at the same moment; read theirs.
            pass
        async with self._transactions.begin(
            TenancyScope(home, org_id=account_id), read_only=True
        ) as session:
            rows = list(
                await session.scalars(
                    select(CalendarCategory)
                    .where(CalendarCategory.account_id == account_id)
                    .order_by(CalendarCategory.position, CalendarCategory.name)
                )
            )
        return tuple(_facts(row) for row in rows)

    async def create(
        self, home: Home, account_id: UUID, name: str, color: str
    ) -> CategoryFacts:
        """A new category; a repeated name in the account is 409."""
        clean, shade = _checked(name, color)
        try:
            async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
                position = await session.scalar(
                    select(func.coalesce(func.max(CalendarCategory.position), -1) + 1).where(
                        CalendarCategory.account_id == account_id
                    )
                )
                row = CalendarCategory(
                    id=new_id(), account_id=account_id, name=clean, color=shade,
                    position=int(position or 0), created_at=datetime.now(UTC),
                )  # fmt: skip
                session.add(row)
                await session.flush()
                facts = _facts(row)
        except IntegrityError as error:
            raise AppError("calendar_category_exists", HTTPStatus.CONFLICT) from error
        return facts

    async def update(
        self, home: Home, account_id: UUID, category_id: UUID, name: str | None, color: str | None
    ) -> CategoryFacts:
        """Rename or recolour one of the account's categories."""
        try:
            async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
                row = await _own(session, account_id, category_id)
                if name is not None:
                    clean, _ = _checked(name, color or row.color)
                    row.name = clean
                if color is not None:
                    _, row.color = _checked(name or row.name, color)
                await session.flush()
                facts = _facts(row)
        except IntegrityError as error:
            raise AppError("calendar_category_exists", HTTPStatus.CONFLICT) from error
        return facts

    async def delete(self, home: Home, account_id: UUID, category_id: UUID) -> None:
        """Remove a category; its events keep their own colour if they have one."""
        async with self._transactions.begin(TenancyScope(home, org_id=account_id)) as session:
            await _own(session, account_id, category_id)
            await session.execute(
                delete(CalendarCategory).where(
                    CalendarCategory.id == category_id,
                    CalendarCategory.account_id == account_id,
                )
            )


def _checked(name: str, color: str) -> tuple[str, str]:
    clean = " ".join(name.split())
    if not 1 <= len(clean) <= 120:
        raise AppError("calendar_category_name_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    if not COLOR.fullmatch(color):
        raise AppError("calendar_category_color_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
    return clean, color


async def _own(
    session: AsyncSession, account_id: UUID, category_id: UUID
) -> CalendarCategory:
    row = await session.get(CalendarCategory, category_id, with_for_update=True)
    if row is None or row.account_id != account_id:
        raise AppError("calendar_category_not_found", HTTPStatus.NOT_FOUND)
    return row


def _facts(row: CalendarCategory) -> CategoryFacts:
    return CategoryFacts(row.id, row.name, row.color, row.position)
