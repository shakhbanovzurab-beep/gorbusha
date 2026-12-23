"""Held stock under concurrent sends and bulk changes: no oversell, one order of locks."""

import asyncio
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.catalog.application.market_stock import MarketStockService
from gorbusha.features.catalog.contracts.market import CountryLines
from gorbusha.features.catalog.infrastructure.market_records import MarketListing
from gorbusha.features.orders.application.context import ActorContext
from gorbusha.features.orders.application.drafts import AddLine
from gorbusha.features.orders.infrastructure.records import Order
from gorbusha.features.workspaces.contracts import AccountKind
from tests.features.orders.test_send import seed, services
from tests.harness.database_access import DatabaseAccess

BUYERS = 6


@dataclass(slots=True)
class StockCalls:
    """Every stock move the orders asked the catalogue for."""

    moves: list[tuple[str, uuid.UUID, dict[uuid.UUID, int]]] = field(default_factory=list)


@pytest.fixture
def stock_calls(monkeypatch: pytest.MonkeyPatch) -> StockCalls:
    calls = StockCalls()
    for name in ("release", "consume"):
        original = getattr(MarketStockService, name)

        async def recorded(
            self: MarketStockService,
            supplier: uuid.UUID,
            lines: Mapping[uuid.UUID, int],
            *,
            countries: CountryLines | None = None,
            session: AsyncSession | None = None,
            _name: str = name,
            _original: object = original,
        ) -> None:
            calls.moves.append((_name, supplier, dict(lines)))
            move = _original(self, supplier, lines, countries=countries, session=session)  # type: ignore[operator]  # подменённый метод
            await move

        monkeypatch.setattr(MarketStockService, name, recorded)
    return calls


async def stock_of(db: DatabaseAccess, supplier: uuid.UUID) -> tuple[int | None, int]:
    async with db.transactions.begin(TenancyScope(org_id=supplier), read_only=True) as session:
        found = await session.scalar(
            sa.select(MarketListing).where(MarketListing.org_id == supplier)
        )
    assert found is not None
    return found.stock, found.reserved_stock


async def send(
    db: DatabaseAccess, store: uuid.UUID, user: uuid.UUID, lines: list[AddLine]
) -> tuple[uuid.UUID, ...]:
    drafts, sender, _ = services(db)
    draft = await drafts.create(store, user)
    await drafts.add_items(store, draft.id, lines)
    return tuple(order.id for order in await sender.send(store, user, draft.id))


async def test_stores_racing_for_the_last_units_never_oversell(db: DatabaseAccess) -> None:
    _, _, offers = await seed(db)
    # Половина магазинов набирает черновик в обратном порядке поставщиков.
    orders = [
        [AddLine(supplier, product, 2) for supplier, product in (offers, offers[::-1])[turn % 2]]
        for turn in range(BUYERS)
    ]

    buyers = [(await seed(db))[:2] for _ in orders]

    results = await asyncio.gather(
        *(send(db, *buyer, lines) for buyer, lines in zip(buyers, orders, strict=True)),
        return_exceptions=True,
    )

    refused = [result for result in results if isinstance(result, BaseException)]
    assert len(results) - len(refused) == 2
    assert all(isinstance(error, AppError) for error in refused)
    assert {getattr(error, "code", "") for error in refused} == {"stock_unavailable"}
    assert [await stock_of(db, supplier) for supplier, _ in offers] == [(5, 4), (5, 4)]


async def test_one_draft_sent_twice_at_once_makes_its_orders_once(db: DatabaseAccess) -> None:
    store, user, offers = await seed(db)
    drafts, sender, _ = services(db)
    draft = await drafts.create(store, user)
    await drafts.add_items(store, draft.id, [AddLine(*offers[0], 2)])

    first, second = await asyncio.gather(
        sender.send(store, user, draft.id), sender.send(store, user, draft.id)
    )

    assert [order.id for order in first] == [order.id for order in second]
    assert await stock_of(db, offers[0][0]) == (5, 2)


async def test_a_bulk_change_moves_each_supplier_once_with_quantities_added_up(
    db: DatabaseAccess, stock_calls: StockCalls
) -> None:
    store, user, offers = await seed(db)
    backwards = [AddLine(supplier, product, 1) for supplier, product in offers[::-1]]
    ids = (*await send(db, store, user, backwards), *await send(db, store, user, backwards))
    _, _, orders = services(db)

    moved = await orders.bulk_transition(
        ActorContext(store, user, AccountKind.STORE), ids[::-1], "cancelled"
    )

    assert (moved.updated, moved.skipped) == (4, 0)
    assert stock_calls.moves == [
        ("release", supplier, {product: 2}) for supplier, product in sorted(offers)
    ]
    assert [await stock_of(db, supplier) for supplier, _ in offers] == [(5, 0), (5, 0)]
    async with db.transactions.begin(TenancyScope(user, store), read_only=True) as session:
        statuses = set(await session.scalars(sa.select(Order.status)))
    assert statuses == {"cancelled"}
