"""Editing showcase positions while the suppliers' goods stand in it (ADR 0125).

A position may be made of the store's own rows, of a supplier's good or of both. An edit of the
stock changes only the store's units; a price rule belongs to the position whoever supplies
it, so a markup here stays a markup: the retail price follows the supplier's price.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.assortment_read import read_positions
from gorbusha.features.inventory.application.bulk_products import BulkEdit, BulkTarget
from gorbusha.features.inventory.application.supply_accounts import OwnRows, own_rows
from gorbusha.features.inventory.application.supply_read import (
    SupplyRead,
    read_supply_settings,
)
from gorbusha.features.inventory.application.supply_rows import DecisionRows, decision_rows
from gorbusha.features.inventory.domain.markup import MarkupKind
from gorbusha.features.inventory.domain.products import AssortmentItem
from gorbusha.features.inventory.domain.supply import SupplyFacts
from gorbusha.features.inventory.infrastructure.records import StoreProduct
from gorbusha.features.inventory.infrastructure.supply_records import StoreSupplyGood

STOCK_LIMIT = 999_999


@dataclass(frozen=True, slots=True)
class Positions:
    """The showcase of a store with the broadcast on, found by any reference of a good."""

    items: tuple[AssortmentItem, ...]
    supply: SupplyRead

    def find(self, targets: Sequence[BulkTarget]) -> list[AssortmentItem]:
        """The positions these targets name, each once, in the targets' order."""
        by_ref: dict[UUID | str, AssortmentItem] = {}
        for item in self.items:
            by_ref.update(dict.fromkeys(_refs(item), item))
        found: dict[int, AssortmentItem] = {}
        for target in targets:
            ref = target.id or target.product_id or target.supply_sku
            if ref is not None and ref in by_ref:
                found.setdefault(id(by_ref[ref]), by_ref[ref])
        return list(found.values())

    def without_supply(self, targets: Sequence[BulkTarget]) -> tuple[BulkTarget, ...]:
        """The targets left to edit as plain goods of the store."""
        merged = {ref for item in self.items if item.supply is not None for ref in _refs(item)}
        return tuple(
            target
            for target in targets
            if (target.id or target.product_id or target.supply_sku) not in merged
        )


async def broadcast_positions(
    session: AsyncSession, ports: PortDirectory, org_id: UUID
) -> Positions | None:
    """The store's positions, or None while the broadcast is off."""
    if not (await read_supply_settings(session, org_id)).enabled:
        return None
    items, supply = await read_positions(session, ports, org_id)
    return None if supply is None else Positions(items, supply)


async def edit_positions(
    session: AsyncSession,
    org_id: UUID,
    items: Sequence[AssortmentItem],
    edit: BulkEdit,
    now: datetime,
) -> int:
    """Apply one edit to positions that meet the suppliers' goods; how many it changed."""
    rows = await own_rows(session, org_id, now)
    decisions = await decision_rows(
        session, org_id, [item.supply.sku for item in items if item.supply is not None], now
    )
    changed = sum(
        _edit(item, item.supply, edit, (rows, decisions))
        for item in items
        if item.supply is not None
    )
    await session.flush()
    return changed


def _edit(
    item: AssortmentItem,
    facts: SupplyFacts,
    edit: BulkEdit,
    stored: tuple[OwnRows, DecisionRows],
) -> bool:
    rows, decisions = stored
    own = _own(item, facts, rows)
    touched = False
    if edit.category is not None and edit.category.strip()[:120] != item.category:
        name = edit.category.strip()[:120]
        decisions.edit(facts.sku).category = name
        for row in own:
            row.category = name
        touched = True
    wanted = _wanted(facts, edit)
    if wanted is not None and own and wanted != facts.balance:
        moved = own[0].stock_adjustment + wanted - facts.balance
        own[0].stock_adjustment = max(-STOCK_LIMIT, min(STOCK_LIMIT, moved))
        touched = True
    if edit.retail_price_set or edit.markup_percent is not None:
        set_price_rule(decisions.edit(facts.sku), own, edit.retail_price, edit.markup_percent)
        touched = True
    return touched


def set_price_rule(
    decision: StoreSupplyGood,
    own: Sequence[StoreProduct],
    price: Decimal | None,
    markup_percent: Decimal | None,
) -> None:
    """Give the whole position one rule: a price, a markup, or the store's general markup."""
    for row in own:
        row.retail_price = None
    decision.retail_price = None if markup_percent is not None else price
    decision.markup_kind = None if markup_percent is None else MarkupKind.PERCENT.value
    decision.markup_value = markup_percent


def _wanted(facts: SupplyFacts, edit: BulkEdit) -> int | None:
    if edit.stock is not None:
        return edit.stock
    if edit.stock_delta is not None:
        return max(0, facts.balance + edit.stock_delta)
    return None


def _own(item: AssortmentItem, facts: SupplyFacts, rows: OwnRows) -> list[StoreProduct]:
    """The own rows of the position, the one it is shown by first."""
    first = rows.of(item)
    if first is None:
        return []
    others = [row for row_id in facts.rows if (row := rows.by_id(row_id)) is not None]
    others += [rows.by_product(product_id) for product_id in facts.products]
    return list({row.id: row for row in (first, *others)}.values())


def _refs(item: AssortmentItem) -> tuple[UUID | str, ...]:
    own = tuple(ref for ref in (item.id, item.product_id) if ref is not None)
    if item.supply is None:
        return own
    return (*own, *item.supply.rows, *item.supply.products, item.supply.sku)
