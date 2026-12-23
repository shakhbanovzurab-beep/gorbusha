"""Writing the store's decisions about the suppliers' goods and which good a purchase was."""

from collections.abc import Collection, Iterable, Mapping
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.inventory.application.category_tree import key_of
from gorbusha.features.inventory.domain.supply import CATEGORY_NAMES
from gorbusha.features.inventory.infrastructure.supply_records import (
    StoreSupplyGood,
    StoreSupplyLink,
    StoreSupplySettings,
)


class DecisionRows:
    """The decision rows of one transaction; a good gets its row with the first decision."""

    def __init__(
        self, session: AsyncSession, org_id: UUID, now: datetime, rows: Iterable[StoreSupplyGood]
    ) -> None:
        self._session = session
        self._org_id = org_id
        self._now = now
        self._rows = {row.sku: row for row in rows}

    def edit(self, sku: str) -> StoreSupplyGood:
        """The good's row to change."""
        row = self._rows.get(sku)
        if row is None:
            row = StoreSupplyGood(org_id=self._org_id, sku=sku, settled=0)
            self._session.add(row)
            self._rows[sku] = row
        row.updated_at = self._now
        return row


async def decision_rows(
    session: AsyncSession, org_id: UUID, skus: Collection[str], now: datetime
) -> DecisionRows:
    """The stored decisions about these goods."""
    rows = await session.scalars(
        select(StoreSupplyGood).where(
            StoreSupplyGood.org_id == org_id, StoreSupplyGood.sku.in_(tuple(skus))
        )
    )
    return DecisionRows(session, org_id, now, rows)


async def write_links(
    session: AsyncSession, org_id: UUID, links: Mapping[UUID, str], now: datetime
) -> None:
    """Record which good each ordered product is; the last order's answer stands."""
    if not links:
        return
    statement = insert(StoreSupplyLink).values(
        [
            {"org_id": org_id, "product_id": product_id, "sku": sku, "linked_at": now}
            for product_id, sku in links.items()
        ]
    )
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=["org_id", "product_id"],
            set_={"sku": statement.excluded.sku, "linked_at": statement.excluded.linked_at},
        )
    )


async def refile_supply_goods(
    session: AsyncSession, org_id: UUID, keys: Collection[str], name: str, now: datetime
) -> None:
    """Move the suppliers' goods of these categories to `name`; empty means no category.

    Goods filed by the market's category follow through the store's mapping, so the ones a
    supplier brings tomorrow land in the same place.
    """
    settings = await session.get(StoreSupplySettings, org_id, with_for_update=True)
    if settings is not None:
        named = dict(CATEGORY_NAMES) | settings.categories
        moved = {code: name for code, current in named.items() if key_of(current) in keys}
        if moved:
            settings.categories = settings.categories | moved
            settings.updated_at = now
    rows = await session.scalars(
        select(StoreSupplyGood).where(
            StoreSupplyGood.org_id == org_id,
            StoreSupplyGood.category.is_not(None),
            StoreSupplyGood.category != "",
        )
    )
    for row in rows:
        if key_of(row.category or "") in keys:
            row.category = name
            row.updated_at = now
