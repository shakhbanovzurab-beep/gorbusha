"""Writing the store's decisions about the suppliers' goods and which good a purchase was."""

from collections.abc import Collection, Iterable, Mapping
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.inventory.application.category_tree import key_of
from gorbusha.features.inventory.infrastructure.supply_records import (
    StoreSupplyGood,
    StoreSupplyLink,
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
    session: AsyncSession, org_id: UUID, keys: Collection[str], name: str | None, now: datetime
) -> None:
    """Move the goods the store filed itself from these categories to `name`.

    None is for a deleted category: the good is filed automatically again. The goods filed by
    the tree need nothing: their place is computed from the tree at every read (ADR 0128).
    """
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
