"""Keeping the stock true when the broadcast is switched or a position is taken away.

With the broadcast on, a position counts every unit sold under any of its SKUs, and units
sold beyond the stock become a debt to buy (ADR 0125). Three moments need the numbers moved
between the store's own rows and the position: switching on, switching off and removal. Each
keeps the shown stock and never invents or loses a debt.
"""

from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.inventory.application.product_rows import mark_hidden, settings_row
from gorbusha.features.inventory.application.supply_read import SupplyRead
from gorbusha.features.inventory.application.supply_rows import decision_rows, write_links
from gorbusha.features.inventory.domain.positions import balance_of, by_priority, row_balance
from gorbusha.features.inventory.domain.products import AssortmentItem, normalize_sku
from gorbusha.features.inventory.infrastructure.records import StoreProduct


class OwnRows:
    """The store's product rows of one transaction; a bought good gets its row when needed."""

    def __init__(
        self, session: AsyncSession, org_id: UUID, now: datetime, rows: Iterable[StoreProduct]
    ) -> None:
        self._session = session
        self._org_id = org_id
        self._now = now
        found = list(rows)
        self._by_id = {row.id: row for row in found}
        self._by_product = {row.product_id: row for row in found if row.product_id is not None}

    def of(self, item: AssortmentItem) -> StoreProduct | None:
        """The row behind an own good."""
        if item.id is not None:
            return self.by_id(item.id)
        return None if item.product_id is None else self.by_product(item.product_id)

    def by_id(self, row_id: UUID) -> StoreProduct | None:
        """A stored row, marked as changed now."""
        row = self._by_id.get(row_id)
        if row is not None:
            row.updated_at = self._now
        return row

    def by_product(self, product_id: UUID) -> StoreProduct:
        """The row of a bought good, created with its first change."""
        row = self._by_product.get(product_id)
        if row is None:
            row = settings_row(self._org_id, product_id, self._now)
            self._session.add(row)
            self._by_product[product_id] = row
            self._by_id[row.id] = row
        row.updated_at = self._now
        return row


async def own_rows(session: AsyncSession, org_id: UUID, now: datetime) -> OwnRows:
    """Every product row of the store."""
    rows = await session.scalars(select(StoreProduct).where(StoreProduct.org_id == org_id))
    return OwnRows(session, org_id, now, rows)


async def open_accounts(
    session: AsyncSession,
    org_id: UUID,
    own: Sequence[AssortmentItem],
    supply: SupplyRead,
    now: datetime,
) -> None:
    """Switching on: earlier sales beyond the stock are history, not goods to buy.

    The store had sold them without the suppliers, so their rows start from zero. Which good
    every bought product is gets recorded while the supplier still lists it.
    """
    rows = await own_rows(session, org_id, now)
    for item in own:
        missing = -row_balance(item)
        if missing > 0 and (row := rows.of(item)) is not None:
            row.stock_adjustment = min(999_999, row.stock_adjustment + missing)
    found = {
        item.product_id: listing.identity.key
        for item in own
        if item.product_id is not None
        and item.product_id not in supply.links
        and (listing := supply.market.by_product.get(item.product_id)) is not None
    }
    await write_links(session, org_id, found, now)


async def close_accounts(
    session: AsyncSession,
    org_id: UUID,
    own: Sequence[AssortmentItem],
    supply: SupplyRead,
    now: datetime,
) -> None:
    """Switching off: the own rows take over the units each position really has.

    What the store still owes its buyers stays with the position and returns with the switch.
    """
    view = supply.view
    groups: dict[str, list[AssortmentItem]] = {}
    for item in own:
        ref = item.id or item.product_id
        if ref is not None and (key := view.keys.get(ref)) is not None:
            groups.setdefault(key, []).append(item)
    rows = await own_rows(session, org_id, now)
    decisions = await decision_rows(session, org_id, tuple(groups), now)
    for key, members in groups.items():
        balance = balance_of(key, members, view)
        if [max(0, row_balance(item)) for item in members] == [balance]:
            continue
        for item, units in _shared_out(members, max(0, balance)):
            change = units - row_balance(item)
            if change and (row := rows.of(item)) is not None:
                row.stock_adjustment += change
        decisions.edit(key).settled = _settled(key, balance, view.sold)


async def remove_positions(
    session: AsyncSession,
    org_id: UUID,
    items: Sequence[AssortmentItem],
    supply: SupplyRead,
    now: datetime,
) -> None:
    """Take whole positions off the showcase: own rows go, the supplier's units stay out.

    A bought good is hidden at a zero balance, so a later delivery brings only its own units.
    """
    rows = await own_rows(session, org_id, now)
    decisions = await decision_rows(
        session, org_id, [item.supply.sku for item in items if item.supply is not None], now
    )
    for item in items:
        if item.supply is None:
            continue
        decision = decisions.edit(item.supply.sku)
        decision.included = False
        if not item.supply.rows and not item.supply.products:
            continue
        decision.settled = _settled(item.supply.sku, item.supply.balance, supply.view.sold)
        for row_id in item.supply.rows:
            row = rows.by_id(row_id)
            if row is not None and row.manual:
                await session.delete(row)
        for product_id in item.supply.products:
            mark_hidden(rows.by_product(product_id), now)
    await session.flush()


def _settled(key: str, balance: int, sold: Mapping[str, int]) -> int:
    """The correction that leaves the position, without own rows, only with its debt."""
    return sold.get(normalize_sku(key), 0) + min(0, balance)


def _shared_out(rows: Sequence[AssortmentItem], units: int) -> list[tuple[AssortmentItem, int]]:
    """The position's units over its rows: each keeps what it has, the first takes the rest."""
    first, *others = by_priority(rows)
    left = units
    shares: list[tuple[AssortmentItem, int]] = []
    for item in others:
        part = min(left, max(0, row_balance(item)))
        left -= part
        shares.append((item, part))
    return [(first, left), *shares]
