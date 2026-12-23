"""The store's desk for the suppliers' goods: the scope, the overlaps and single decisions."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from http import HTTPStatus
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.trade_lock import lock_account_trade
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.markup_row import read_markup
from gorbusha.features.inventory.application.position_edit import (
    Positions,
    broadcast_positions,
    set_price_rule,
)
from gorbusha.features.inventory.application.price_changes import announce_prices
from gorbusha.features.inventory.application.supply_goods import (
    SupplyFilters,
    SupplyGood,
    goods_of,
    matching,
)
from gorbusha.features.inventory.application.supply_rows import decision_rows
from gorbusha.features.inventory.domain.supply import SupplyScope
from gorbusha.features.inventory.infrastructure.records import StoreProduct
from gorbusha.features.inventory.infrastructure.supply_records import (
    StoreSupplyGood,
    StoreSupplySettings,
)

PAGE_MAX = 100


@dataclass(frozen=True, slots=True)
class SupplierFacts:
    """One supplier of the market and whether the store shows its goods."""

    id: UUID
    name: str
    goods: int
    enabled: bool


@dataclass(frozen=True, slots=True)
class SupplyOverview:
    """The broadcast's setup and what it gives the showcase now."""

    enabled: bool
    scope: SupplyScope
    suppliers: tuple[SupplierFacts, ...] = ()
    goods: int = 0
    broadcast: int = 0
    overlaps: int = 0
    # Товары в трансляции, которых покупатель не видит: цены им не даёт ни одна наценка.
    unpriced: int = 0


@dataclass(frozen=True, slots=True)
class SupplyChange:
    """New general settings; an absent field stays as it was."""

    scope: SupplyScope | None = None
    suppliers_off: frozenset[UUID] | None = None


@dataclass(frozen=True, slots=True)
class DecisionEdit:
    """One decision for several goods; an absent field stays as it was."""

    included: bool | None = None
    supplier_set: bool = False
    supplier_id: UUID | None = None
    price_set: bool = False
    markup_percent: Decimal | None = None
    retail_price: Decimal | None = None


@dataclass(frozen=True, slots=True)
class SupplyPage:
    """One page of the suppliers' goods."""

    items: tuple[SupplyGood, ...]
    next_cursor: str | None
    total: int


class SupplyDesk:
    """Reads and changes what a store takes from the suppliers into its showcase."""

    def __init__(self, transactions: Transactions, ports: PortDirectory) -> None:
        self._transactions = transactions
        self._ports = ports

    async def overview(self, org_id: UUID) -> SupplyOverview:
        """The broadcast's settings and counts; only its state while it is off."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            positions = await broadcast_positions(session, self._ports, org_id)
            markup = await read_markup(session, org_id)
        if positions is None:
            return SupplyOverview(enabled=False, scope=SupplyScope.ALL)
        settings = positions.supply.view.settings
        listings = [item for items in positions.supply.market.by_key.values() for item in items]
        names = {item.supplier_id: item.supplier_name for item in listings}
        counts = {supplier: 0 for supplier in names}
        for item in listings:
            counts[item.supplier_id] += 1
        goods = goods_of(positions, markup)
        shown = [good for good in goods if good.broadcast]
        return SupplyOverview(
            enabled=True,
            scope=settings.scope,
            suppliers=tuple(
                SupplierFacts(
                    supplier, name, counts[supplier], supplier not in settings.suppliers_off
                )
                for supplier, name in sorted(names.items(), key=lambda pair: pair[1].casefold())
            ),
            goods=len(goods),
            broadcast=len(shown),
            overlaps=sum(1 for good in goods if good.overlap),
            unpriced=sum(1 for good in shown if good.retail_price is None),
        )

    async def change(self, org_id: UUID, change: SupplyChange) -> SupplyOverview:
        """Set the scope and the suppliers, and bring the open sales to the new prices."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await lock_account_trade(session, org_id)
            row = await session.get(StoreSupplySettings, org_id, with_for_update=True)
            if row is None or not row.enabled:
                raise AppError("store_supply_off", HTTPStatus.CONFLICT)
            if change.scope is not None:
                row.scope = change.scope.value
            if change.suppliers_off is not None:
                row.suppliers_off = sorted(str(item) for item in change.suppliers_off)
            row.updated_at = datetime.now(UTC)
            await announce_prices(session, self._ports, org_id)
        return await self.overview(org_id)

    async def goods(
        self, org_id: UUID, filters: SupplyFilters, cursor: str | None, limit: int
    ) -> SupplyPage:
        """One page of the market's goods with every supplier's offer of each."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            positions = await self._positions(session, org_id)
            markup = await read_markup(session, org_id)
        found = matching(goods_of(positions, markup), filters)
        start = 0
        if cursor is not None:
            start = next(
                (index + 1 for index, good in enumerate(found) if good.sku == cursor), len(found)
            )
        size = max(1, min(limit, PAGE_MAX))
        page = found[start : start + size]
        more = page[-1].sku if page and start + size < len(found) else None
        return SupplyPage(tuple(page), more, len(found))

    async def decide(
        self, org_id: UUID, wanted: tuple[str, ...] | SupplyFilters, edit: DecisionEdit
    ) -> int:
        """Apply one decision to the named goods or to all that fit; how many it reached.

        A preferred supplier is set only where it has the good, so one choice may go over a
        whole group of overlapping goods.
        """
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            await lock_account_trade(session, org_id)
            positions = await self._positions(session, org_id)
            goods = goods_of(positions, await read_markup(session, org_id))
            chosen = _chosen(goods, wanted)
            if edit.supplier_set and edit.supplier_id is not None:
                chosen = [
                    good
                    for good in chosen
                    if any(offer.supplier_id == edit.supplier_id for offer in good.offers)
                ]
            now = datetime.now(UTC)
            rows = await decision_rows(session, org_id, [good.sku for good in chosen], now)
            for good in chosen:
                _write(rows.edit(good.sku), edit, await _own_rows(session, good, edit))
            if chosen:
                await announce_prices(session, self._ports, org_id)
            return len(chosen)

    async def _positions(self, session: AsyncSession, org_id: UUID) -> Positions:
        positions = await broadcast_positions(session, self._ports, org_id)
        if positions is None:
            raise AppError("store_supply_off", HTTPStatus.CONFLICT)
        return positions


def _chosen(
    goods: Sequence[SupplyGood], wanted: tuple[str, ...] | SupplyFilters
) -> list[SupplyGood]:
    if isinstance(wanted, SupplyFilters):
        return matching(goods, wanted)
    keys = frozenset(wanted)
    return [good for good in goods if good.sku in keys]


async def _own_rows(
    session: AsyncSession, good: SupplyGood, edit: DecisionEdit
) -> list[StoreProduct]:
    """The store's own rows of the good, when the edit replaces their price."""
    if not edit.price_set:
        return []
    found = [await session.get(StoreProduct, row_id) for row_id in good.rows]
    return [row for row in found if row is not None]


def _write(row: StoreSupplyGood, edit: DecisionEdit, own: Sequence[StoreProduct]) -> None:
    if edit.included is not None:
        row.included = edit.included
    if edit.supplier_set:
        row.supplier_id = edit.supplier_id
    if edit.price_set:
        set_price_rule(row, own, edit.retail_price, edit.markup_percent)
