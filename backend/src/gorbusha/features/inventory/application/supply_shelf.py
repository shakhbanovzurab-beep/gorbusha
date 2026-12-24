"""The store's desk for the categories of the suppliers' goods (ADR 0128).

Goods are shown by model: a phone in five memories and eight colours is one line and one
decision. A correction reaches as far as the store says: these goods, a whole model, or
everything of the same type and brand, including what suppliers bring later.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Final
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.trade_lock import lock_account_trade
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.search import search_score
from gorbusha.features.inventory.application.category_tree import key_of
from gorbusha.features.inventory.application.position_edit import Positions, broadcast_positions
from gorbusha.features.inventory.application.supply_leftovers import Leftover, leftovers
from gorbusha.features.inventory.application.supply_rows import decision_rows
from gorbusha.features.inventory.domain.filing import line_rule, model_rule
from gorbusha.features.inventory.domain.placement import Doubt
from gorbusha.features.inventory.domain.products import AssortmentItem
from gorbusha.features.inventory.domain.supply import NO_DECISION
from gorbusha.features.inventory.infrastructure.records import StoreProduct, StoreProductCategory
from gorbusha.features.inventory.infrastructure.supply_records import StoreSupplyRule

PAGE_MAX: Final = 100
# Категорию назначил сам магазин: товару, модели или в карточке своего товара.
BY_STORE: Final = "store"


@dataclass(frozen=True, slots=True)
class ShelfModel:
    """One model of the suppliers' goods and where it stands."""

    subject: str
    name: str
    skus: tuple[str, ...]
    # Пусто — без категории; у вариантов одной модели категории могут различаться.
    categories: tuple[str, ...]
    origin: str
    doubt: Doubt | None
    # Правило «всё того же типа и бренда» и сколько товаров оно охватит.
    line: str | None
    line_goods: int
    # Правило, которое сработало: его и снимают, чтобы вернуть автоматическую раскладку.
    rule: str | None
    unplaced: bool


@dataclass(frozen=True, slots=True)
class ShelfPage:
    """One page of models with the totals of the whole broadcast."""

    items: tuple[ShelfModel, ...]
    next_cursor: str | None
    total: int
    placed_goods: int
    unplaced_goods: int
    leftovers: tuple[Leftover, ...] = ()


@dataclass(frozen=True, slots=True)
class ShelfFilters:
    """Which models the desk shows."""

    query: str = ""
    unplaced: bool = False


@dataclass(frozen=True, slots=True)
class ShelfMove:
    """Where to file the named goods; `automatic` returns them to the tree."""

    skus: tuple[str, ...] = ()
    subjects: tuple[str, ...] = ()
    category_id: UUID | None = None
    automatic: bool = False


@dataclass(slots=True)
class _Group:
    line: str | None
    items: list[AssortmentItem] = field(default_factory=list)


class SupplyShelf:
    """Shows where the suppliers' goods stand and takes the store's corrections."""

    def __init__(self, transactions: Transactions, ports: PortDirectory) -> None:
        self._transactions = transactions
        self._ports = ports

    async def read(
        self, org_id: UUID, filters: ShelfFilters, cursor: str | None, limit: int
    ) -> ShelfPage:
        """One page of the models, the ones without a category first."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            positions = await self._positions(session, org_id)
            old = await leftovers(session, org_id, positions.items)
        models = _models(positions)
        placed = sum(len(item.skus) for item in models if not item.unplaced)
        whole = sum(len(item.skus) for item in models)
        found = [item for item in models if _fits(item, filters)]
        start = 0
        if cursor is not None:
            start = next(
                (place + 1 for place, item in enumerate(found) if item.subject == cursor),
                len(found),
            )
        page = found[start : start + max(1, min(limit, PAGE_MAX))]
        more = page[-1].subject if page and start + len(page) < len(found) else None
        return ShelfPage(tuple(page), more, len(found), placed, whole - placed, old)

    async def move(self, org_id: UUID, move: ShelfMove) -> int:
        """File the goods where the store says; how many goods it reached now."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await lock_account_trade(session, org_id)
            name = await _category_name(session, move.category_id)
            positions = await self._positions(session, org_id)
            now = datetime.now(UTC)
            skus = _reached(positions, move)
            if move.subjects:
                await _write_rules(session, org_id, move, now)
                await _forget_narrower(session, org_id, positions, move)
            decisions = await decision_rows(session, org_id, skus, now)
            known = positions.supply.view.decisions
            for sku in skus:
                # Правило действует само; личное решение о товаре его бы перекрыло.
                wanted = None if move.subjects or move.automatic else name
                if known.get(sku, NO_DECISION).category != wanted:
                    decisions.edit(sku).category = wanted
            if not move.automatic:
                await _refile_own(session, org_id, _own_rows(positions, move), name, now)
            return len(skus)

    async def _positions(self, session: AsyncSession, org_id: UUID) -> Positions:
        positions = await broadcast_positions(session, self._ports, org_id)
        if positions is None:
            raise AppError("store_supply_off", HTTPStatus.CONFLICT)
        return positions


def _shown(positions: Positions) -> Iterable[tuple[str, AssortmentItem]]:
    """The positions that hold a supplier's good now, by its key."""
    for item in positions.items:
        if item.supply is not None and item.supply.broadcast:
            yield item.supply.sku, item


def _models(positions: Positions) -> list[ShelfModel]:
    filing = positions.supply.view.filing
    groups: dict[str, _Group] = {}
    lines: dict[str, int] = {}
    for sku, item in _shown(positions):
        good = filing.goods[sku]
        line = line_rule(good)
        if line is not None:
            lines[line] = lines.get(line, 0) + 1
        groups.setdefault(model_rule(good), _Group(line)).items.append(item)
    models = [
        _model(positions, subject, group, lines.get(group.line or "", 0))
        for subject, group in groups.items()
    ]
    return sorted(models, key=lambda item: (not item.unplaced, item.name.casefold(), item.subject))


def _model(positions: Positions, subject: str, group: _Group, line_goods: int) -> ShelfModel:
    view = positions.supply.view
    items = sorted(group.items, key=lambda item: (item.category != "", item.name.casefold()))
    skus = tuple(item.supply.sku for item in items if item.supply is not None)
    first = view.filing.place(skus[0])
    decided = view.decisions.get(skus[0], NO_DECISION).category is not None
    own = items[0].category != first.name
    return ShelfModel(
        subject=subject,
        name=items[0].name,
        skus=skus,
        categories=tuple(dict.fromkeys(item.category for item in items)),
        origin=BY_STORE if decided or own else first.origin.value,
        doubt=None if items[0].category or decided else first.doubt,
        line=group.line,
        line_goods=line_goods,
        rule=first.rule,
        # «Без категории» по решению магазина — ответ, а не пробел.
        unplaced=not items[0].category and not decided and first.doubt is not None,
    )


def _fits(item: ShelfModel, filters: ShelfFilters) -> bool:
    if filters.unplaced and not item.unplaced:
        return False
    query = filters.query.strip()
    return not query or search_score(query, [item.name, *item.categories]) > 0


def _reached(positions: Positions, move: ShelfMove) -> list[str]:
    """The goods the move is about: named ones, or all of the named models and lines."""
    goods = positions.supply.view.filing.goods
    wanted, subjects = frozenset(move.skus), frozenset(move.subjects)
    return [
        sku
        for sku, _ in _shown(positions)
        if sku in wanted
        or model_rule(goods[sku]) in subjects
        or (line_rule(goods[sku]) or "") in subjects
    ]


def _own_rows(positions: Positions, move: ShelfMove) -> list[UUID]:
    """The store's own rows of the goods and models it named: their category would hide the
    new one. A rule for a whole line leaves the goods the store filed itself where they are."""
    goods = positions.supply.view.filing.goods
    return [
        row
        for sku, item in _shown(positions)
        if (sku in move.skus or model_rule(goods[sku]) in move.subjects) and item.supply is not None
        for row in item.supply.rows
    ]


async def _category_name(session: AsyncSession, category_id: UUID | None) -> str:
    if category_id is None:
        return ""
    row = await session.get(StoreProductCategory, category_id)
    if row is None:
        raise AppError("store_category_not_found", HTTPStatus.NOT_FOUND)
    return row.name


async def _write_rules(session: AsyncSession, org_id: UUID, move: ShelfMove, now: datetime) -> None:
    if move.automatic:
        await session.execute(
            delete(StoreSupplyRule).where(
                StoreSupplyRule.org_id == org_id, StoreSupplyRule.subject.in_(move.subjects)
            )
        )
        return
    statement = insert(StoreSupplyRule).values(
        [
            {
                "org_id": org_id,
                "subject": subject,
                "category_id": move.category_id,
                "updated_at": now,
            }
            for subject in dict.fromkeys(move.subjects)
        ]
    )
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=["org_id", "subject"],
            set_={
                "category_id": statement.excluded.category_id,
                "updated_at": statement.excluded.updated_at,
            },
        )
    )


async def _forget_narrower(
    session: AsyncSession, org_id: UUID, positions: Positions, move: ShelfMove
) -> None:
    """A rule for a whole line replaces the earlier rules about its single models."""
    lines = {item for item in move.subjects if item.startswith("line:")}
    goods = positions.supply.view.filing.goods.values()
    models = {model_rule(good) for good in goods if line_rule(good) in lines}
    if models:
        await session.execute(
            delete(StoreSupplyRule).where(
                StoreSupplyRule.org_id == org_id, StoreSupplyRule.subject.in_(models)
            )
        )


async def _refile_own(
    session: AsyncSession, org_id: UUID, ids: Sequence[UUID], name: str, now: datetime
) -> None:
    rows = await session.scalars(
        select(StoreProduct).where(StoreProduct.org_id == org_id, StoreProduct.id.in_(ids))
    )
    for row in rows:
        if key_of(row.category) != key_of(name):
            row.category = name
            row.updated_at = now
